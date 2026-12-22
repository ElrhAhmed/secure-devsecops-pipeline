import type {
  CheckEvent,
  Detection,
  PreviewFile,
  ProjectFile,
  Proposal,
  ProposalRequest,
  Site,
  Stack,
  StarterSpec,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    /** The setting that the server refused, if it was one. */
    readonly field: string | null = null,
  ) {
    super(message);
  }
}

async function send(path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, {
      signal: signal ?? null,
      ...(body !== undefined && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("The server can't be reached. Check your connection and try again.");
  }
  if (!response.ok) throw await readError(response);
  return response;
}

async function readError(response: Response): Promise<ApiError> {
  const data = (await response.json().catch(() => null)) as { detail?: unknown; field?: unknown } | null;
  if (typeof data?.detail !== "string") {
    return new ApiError("The server couldn't complete the request. Try again in a moment.");
  }
  return new ApiError(data.detail, typeof data.field === "string" ? data.field : null);
}

async function json<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  return (await send(path, body, signal)).json() as Promise<T>;
}

export const getSite = () => json<Site>("/api/site");

export const previewStarter = (spec: StarterSpec, signal?: AbortSignal) =>
  json<PreviewFile[]>("/api/starter/preview", spec, signal);

export const detectProject = (folder: string, files: ProjectFile[], stack: Stack | null) =>
  json<Detection>("/api/existing/detect", { folder, files, stack });

export const previewProposal = (request: ProposalRequest, signal?: AbortSignal) =>
  json<Proposal>("/api/existing/preview", request, signal);

/** Fetches the archive before saving it, so a failure can be reported. */
async function saveArchive(path: string, body: unknown, name: string): Promise<void> {
  const archive = await (await send(path, body)).blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(archive);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export const downloadStarter = (spec: StarterSpec) =>
  saveArchive("/api/starter/archive", spec, `${spec.name}.zip`);

export const downloadProposal = (request: ProposalRequest) =>
  saveArchive("/api/existing/archive", request, `${request.settings.name}-docker.zip`);

/** Runs a build check and reports each event as it arrives. */
export async function runCheck(
  path: "/api/checks/starter" | "/api/checks/existing",
  body: unknown,
  signal: AbortSignal,
  onEvent: (event: CheckEvent) => void,
): Promise<void> {
  const reader = (await send(path, body, signal)).body?.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const chunk = await reader?.read();
    if (!chunk || chunk.done) return;
    const lines = (rest + chunk.value).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) onEvent(JSON.parse(line) as CheckEvent);
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}
