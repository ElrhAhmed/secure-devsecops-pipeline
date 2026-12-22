import { useState, type ComponentProps, type FormEvent } from "react";
import { Answer } from "../components/Answer";
import { Segments } from "../components/Choices";
import { Prose } from "../components/Prose";
import { ApiError, errorMessage } from "../lib/api";
import type { Selection } from "../lib/folder";
import { STACKS, plural } from "../lib/format";
import { useSite } from "../lib/site";
import type { ContainerSettings, Detection, PackageManager, Service, Stack } from "../lib/types";

const MANAGERS: Record<Stack, PackageManager[]> = {
  python: ["pip", "poetry", "uv", "pipenv"],
  node: ["npm", "yarn", "pnpm"],
};
const DATE = new Intl.DateTimeFormat("en", { month: "long", year: "numeric" });

type Field = keyof ContainerSettings;
type Errors = Partial<Record<Field | "form", string>>;

interface ConfirmSettingsProps {
  path: string;
  detection: Detection;
  selection: Selection;
  initialSettings: ContainerSettings;
  onStackChange: (stack: Stack) => Promise<void>;
  onConfirm: (settings: ContainerSettings) => Promise<void>;
  onBack: () => void;
}

const words = (text: string) => text.split(/[\s,]+/).filter(Boolean);

function findGaps(settings: ContainerSettings): Errors {
  const errors: Errors = {};
  if (settings.name.length < 2) errors.name = "Enter a name with at least 2 characters.";
  if (!settings.version) errors.version = "Choose the version that the application runs on today.";
  if (!settings.static_folder && !settings.start_command?.trim()) {
    errors.start_command = "Enter the command that starts the application.";
  }
  if (settings.port !== null && (settings.port < 1024 || settings.port > 65535)) {
    errors.port = "Use a port from 1024 to 65535. The application doesn't run as root, so lower ones can fail.";
  }
  return errors;
}

export function ConfirmSettings(props: ConfirmSettingsProps) {
  const { path, detection, selection, initialSettings, onStackChange, onConfirm, onBack } = props;
  const { runtimes, services } = useSite();
  const [settings, setSettings] = useState(initialSettings);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const { evidence, notices } = detection;
  const { stack } = settings;
  const open = Object.values(evidence).filter(({ status }) => status !== "found").length;

  function change(changes: Partial<ContainerSettings>) {
    setSettings((current) => ({ ...current, ...changes }));
    setErrors((current) => {
      const changed = Object.keys(changes);
      return Object.fromEntries(Object.entries(current).filter(([field]) => !changed.includes(field)));
    });
  }

  function showErrors(found: Errors) {
    setErrors(found);
    const first = Object.keys(found)[0];
    if (!first) return;
    requestAnimationFrame(() => {
      const control = document.getElementById(first);
      const details = control?.closest("details");
      if (details) details.open = true;
      control?.focus();
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const gaps = findGaps(settings);
    if (Object.keys(gaps).length > 0) return showErrors(gaps);
    setBusy(true);
    try {
      await onConfirm(settings);
    } catch (error) {
      const field = error instanceof ApiError && error.field && error.field in settings ? error.field : "form";
      showErrors({ [field]: errorMessage(error) });
      setBusy(false);
    }
  }

  const text = (field: Field, props: ComponentProps<"input"> = {}) => ({
    id: field,
    className: "input",
    autoComplete: "off",
    spellCheck: false,
    "aria-invalid": errors[field] !== undefined,
    "aria-describedby": `${field}-hint${errors[field] ? ` ${field}-error` : ""}`,
    ...props,
  });
  const answer = (field: Field) => ({ id: field, evidence: evidence[field], error: errors[field] });

  return (
    <main className="step confirm">
      <h1>How {path} runs</h1>
      <p className="lead">
        {open === 0 ? "Every setting was found in the project's files." : `${plural(open, "setting")} to check.`} Read
        from {plural(selection.files.length, "file")}.
        {selection.skipped.length > 0 && ` Not sent: ${selection.skipped.slice(0, 6).join(", ")}.`}
      </p>

      {notices.length > 0 && (
        <ul className="notices">
          {notices.map(({ title, text: explanation }) => (
            <li key={title}>
              <strong>{title}</strong>
              <p>
                <Prose text={explanation} />
              </p>
            </li>
          ))}
        </ul>
      )}

      <form noValidate onSubmit={(event) => void submit(event)}>
        <Answer {...answer("name")} label="Name">
          <input
            {...text("name", { maxLength: 60 })}
            value={settings.name}
            onChange={(event) => change({ name: event.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-") })}
          />
        </Answer>

        <Answer {...answer("stack")} label="Language" isGroup>
          <Segments
            hideLegend
            legend="Language"
            options={STACKS}
            value={stack}
            onChange={(next) => {
              onStackChange(next).catch((error: unknown) => setErrors({ form: errorMessage(error) }));
            }}
          />
        </Answer>

        <Answer {...answer("version")} label={`${STACKS[stack]} version`}>
          <select
            {...(text("version") as ComponentProps<"select">)}
            value={settings.version ?? ""}
            onChange={(event) => change({ version: event.target.value || null })}
          >
            {!settings.version && <option value="">Choose a version</option>}
            {runtimes[stack].map(({ version, is_supported, supported_until }) => (
              <option key={version} value={version}>
                {version} ({is_supported ? "supported until" : "support ended in"}{" "}
                {DATE.format(new Date(supported_until))})
              </option>
            ))}
          </select>
        </Answer>

        <Answer {...answer("package_manager")} label="Package manager">
          <select
            {...(text("package_manager") as ComponentProps<"select">)}
            value={settings.package_manager}
            onChange={(event) =>
              change({ package_manager: event.target.value as PackageManager, manager_version: null })
            }
          >
            {MANAGERS[stack].map((manager) => (
              <option key={manager}>{manager}</option>
            ))}
          </select>
        </Answer>

        <Answer {...answer("build_command")} label="Build command" hint="Runs once while the image is built. Optional.">
          <input
            {...text("build_command", { maxLength: 400 })}
            value={settings.build_command}
            onChange={(event) => change({ build_command: event.target.value })}
          />
        </Answer>

        {settings.static_folder !== null ? (
          <Answer {...answer("static_folder")} label="Folder of the built site">
            <input
              {...text("static_folder", { maxLength: 200 })}
              value={settings.static_folder}
              onChange={(event) => change({ static_folder: event.target.value })}
            />
          </Answer>
        ) : (
          <Answer
            {...answer("start_command")}
            label="Start command"
            hint="Used in production. $PORT stands for the port below."
          >
            <input
              {...text("start_command", { maxLength: 400 })}
              value={settings.start_command ?? ""}
              onChange={(event) => change({ start_command: event.target.value })}
            />
          </Answer>
        )}

        <Answer
          {...answer("dev_command")}
          label="Development command"
          hint="Used while you work on the code. Without one, the start command runs."
        >
          <input
            {...text("dev_command", { maxLength: 400 })}
            value={settings.dev_command}
            onChange={(event) => change({ dev_command: event.target.value })}
          />
        </Answer>

        <Answer {...answer("port")} label="Port">
          <input
            {...text("port", { inputMode: "numeric", maxLength: 5 })}
            value={settings.port ?? ""}
            onChange={(event) => {
              const digits = event.target.value.replace(/\D/g, "");
              change({ port: digits ? Number(digits) : null });
            }}
          />
        </Answer>

        {settings.static_folder === null && (
          <Answer {...answer("health_path")} label="Health check path">
            <input
              {...text("health_path", { maxLength: 120, placeholder: "/health" })}
              value={settings.health_path ?? ""}
              onChange={(event) => change({ health_path: event.target.value.trim() || null })}
            />
          </Answer>
        )}

        <Answer
          {...answer("services")}
          label="Services"
          isGroup
          hint="Added to the Compose file for work on your computer."
        >
          <div className="checks">
            {(Object.entries(services) as [Service, string][]).map(([service, label]) => (
              <label className="check" key={service}>
                <input
                  type="checkbox"
                  checked={settings.services.includes(service)}
                  onChange={({ target }) =>
                    change({
                      services: target.checked
                        ? [...settings.services, service]
                        : settings.services.filter((other) => other !== service),
                    })
                  }
                />
                {label}
              </label>
            ))}
          </div>
        </Answer>

        <details>
          <summary>System packages and folders</summary>
          <WordsAnswer
            {...answer("build_packages")}
            label="Debian packages to build"
            hint="Separated by spaces. They stay out of the final image."
            input={text("build_packages")}
            value={settings.build_packages}
            onChange={(build_packages) => change({ build_packages })}
          />
          <WordsAnswer
            {...answer("runtime_packages")}
            label="Debian packages to run"
            input={text("runtime_packages")}
            value={settings.runtime_packages}
            onChange={(runtime_packages) => change({ runtime_packages })}
          />
          <WordsAnswer
            {...answer("writable_folders")}
            label="Folders the application writes to"
            hint="Such as uploads. The application can't change other files of the image."
            input={text("writable_folders")}
            value={settings.writable_folders}
            onChange={(writable_folders) => change({ writable_folders })}
          />
        </details>

        <div className="step-actions">
          {errors.form && (
            <p className="error-text" id="form" tabIndex={-1} role="alert">
              {errors.form}
            </p>
          )}
          <button className="button main large" type="submit" aria-busy={busy} disabled={busy}>
            {busy ? "Writing" : "Create the Docker files"}
          </button>
          <button className="text-button" type="button" onClick={onBack}>
            Choose another folder
          </button>
        </div>
      </form>
    </main>
  );
}

interface WordsAnswerProps extends Omit<ComponentProps<typeof Answer>, "children"> {
  input: ComponentProps<"input">;
  value: string[];
  onChange: (value: string[]) => void;
}

/** A list typed as words. It keeps the text as it is, so spaces can be typed. */
function WordsAnswer({ input, value, onChange, ...answer }: WordsAnswerProps) {
  const [text, setText] = useState(value.join(" "));
  return (
    <Answer {...answer}>
      <input
        {...input}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          onChange(words(event.target.value));
        }}
      />
    </Answer>
  );
}
