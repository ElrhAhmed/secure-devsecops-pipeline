export type Stack = "python" | "node";
export type Service = "postgres" | "mysql" | "redis";
export type PackageManager = "pip" | "poetry" | "uv" | "pipenv" | "npm" | "yarn" | "pnpm";
export type Mode = "fix" | "replace";

export interface RuntimeChoice {
  version: string;
  supported_until: string;
  is_supported: boolean;
}

export interface Site {
  name: string;
  build_checks: boolean;
  runtimes: Record<Stack, RuntimeChoice[]>;
  services: Record<Service, string>;
}

export interface StarterSpec {
  name: string;
  description: string;
  stack: Stack;
  postgres: boolean;
  redis: boolean;
}

export type Token = [style: string, text: string];

export interface PreviewFile {
  path: string;
  content: string;
  /** Empty for lockfiles, which are shown without highlighting. */
  lines: Token[][] | null;
}

export interface ProjectFile {
  path: string;
  content: string;
}

export interface ContainerSettings {
  name: string;
  stack: Stack;
  version: string | null;
  package_manager: PackageManager;
  install_files: string[];
  manager_version: string | null;
  install_needs_source: boolean;
  build_command: string;
  start_command: string | null;
  dev_command: string;
  static_folder: string | null;
  port: number | null;
  health_path: string | null;
  build_packages: string[];
  runtime_packages: string[];
  writable_folders: string[];
  services: Service[];
  variables: string[];
}

export interface Evidence {
  status: "found" | "check" | "missing";
  file: string | null;
  line: number | null;
  note: string;
}

export interface Notice {
  title: string;
  text: string;
}

export interface Detection {
  settings: ContainerSettings;
  evidence: Partial<Record<keyof ContainerSettings, Evidence>>;
  notices: Notice[];
}

export interface ProposalRequest {
  settings: ContainerSettings;
  docker_files: ProjectFile[];
  mode: Mode;
  declined: string[];
}

export interface Finding {
  id: string;
  file: string;
  title: string;
  why: string;
  line: number;
  before: string | null;
  after: string | null;
}

export interface Proposal {
  current: PreviewFile[];
  files: PreviewFile[];
  findings: Finding[];
}

export interface CheckEvent {
  log?: string;
  passed?: boolean;
  message?: string;
}
