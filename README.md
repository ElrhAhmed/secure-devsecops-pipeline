# Enterprise DevSecOps Pipeline

[![Pipeline status](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/badges/main/pipeline.svg)](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/-/pipelines)

A GitLab CI/CD pipeline that takes an application from a merge request to Kubernetes on AWS, and
stops every version that fails a quality or security check. The application it delivers is
[Tenon](#the-application-tenon), a web tool that writes Docker files for Python and Node.js projects.

| Question | Answer |
|---|---|
| What has to pass before an image is built? | 12 jobs: linting, tests, code, packages, secrets, Dockerfile, Helm chart and Terraform |
| Is the released image the one that was scanned? | Yes. One file goes through build, scan and release, and its digest is compared in the registry |
| Which AWS keys are stored in GitLab? | None. The jobs that use AWS get temporary credentials through OpenID Connect |
| What happens when a deployment fails? | Helm restores the previous version. [Tested on EKS](#rollback-test): 117 of 117 requests were answered |

**Built with:** GitLab CI/CD, Docker, Terraform, AWS (IAM, ECR, EKS), Kubernetes, Helm, Trivy,
Checkov, Gitleaks, Bandit, pip-audit, Python and TypeScript.

> The EKS cluster was temporary. It was created on 23 December 2026 to test the deployment, and the
> application never had a public address. The results below were recorded while it was running.

## Contents

- [The problem](#the-problem)
- [Architecture](#architecture)
- [Pipeline](#pipeline)
- [Security decisions](#security-decisions)
- [Proof](#proof)
- [Problems solved](#problems-solved)
- [The application: Tenon](#the-application-tenon)
- [Repository map](#repository-map)
- [Run it on your computer](#run-it-on-your-computer)
- [Deploy it to AWS](#deploy-it-to-aws)
- [Limits](#limits)
- [Develop](#develop)
- [Licence](#licence)

## The problem

This project deals with three problems of delivery pipelines:

1. Security checks that only warn let vulnerable versions through.
2. A cloud key stored in the CI system doesn't expire, and works for anyone who gets hold of it.
3. A broken deployment stays broken until somebody notices and repairs it.

Here, every check can block a release, AWS trusts only the `main` branch of this project, and a
deployment that doesn't become healthy is undone automatically.

## Architecture

```mermaid
flowchart TB
    mr([Merge request or main]) --> checks

    subgraph gitlab [GitLab CI/CD]
        checks[Lint, test and security checks] --> build[Build and start the image]
        build --> scan[Scan the image with Trivy]
        scan -->|main only| plan[Show the Terraform plan]
        plan --> publish[Publish]
        publish -->|started by hand| deploy[Deploy with Helm]
    end

    checks -->|a check fails| stop([Release blocked])
    scan -->|HIGH or CRITICAL| stop

    subgraph aws [AWS, Paris region]
        ecr[(ECR registry<br>immutable tags)]
        subgraph eks [EKS cluster, 2 nodes]
            subgraph ns [Namespace tenon]
                service[Service<br>no public address] --> pods[2 Tenon pods]
            end
        end
    end

    publish -->|image tagged with the commit| ecr
    deploy --> ns
    ecr -->|pull| pods
    admin([Administrator]) -->|kubectl port-forward| service
```

Terraform describes the AWS side in two separate parts, each with its own state in GitLab:

- [`infrastructure/registry`](infrastructure/registry) is permanent: the image registry, the trust
  between GitLab and AWS, and the roles that publish images and read the infrastructure.
- [`infrastructure/cluster`](infrastructure/cluster) is temporary: the network, the EKS cluster and
  the role that deploys. Deleting it doesn't touch the published images.

### Signing in to AWS without a key

```mermaid
sequenceDiagram
    participant Job as GitLab job
    participant STS as AWS STS
    participant AWS as ECR or EKS
    Note over Job: GitLab signs a token that names<br>the project and the branch
    Job->>STS: Token and requested role
    alt This project, main branch
        STS-->>Job: Credentials for one hour at most
        Job->>AWS: Plan, publish or deploy
    else Any other project or branch
        STS-->>Job: Access denied
    end
```

### Changing the infrastructure

```text
merge request: format, tests, Checkov  >  main: terraform plan  >  a person reviews it  >  terraform apply
```

The pipeline shows what would change on AWS, but doesn't apply it. A pipeline that creates IAM roles
could give itself any right, and then everyone who gets code into `main` could take over the account.
Its role can only read, and an administrator applies the plan.

## Pipeline

It runs on every merge request and on `main`. A stage starts when all jobs of the previous one have
passed, and GitLab doesn't allow a merge while the pipeline is red. The configuration is in
[`.gitlab-ci.yml`](.gitlab-ci.yml).

| Stage | Job | Tool | What it checks | What blocks the release |
|---|---|---|---|---|
| `lint` | `lint` | Ruff | Python errors and format | Any finding |
| | `frontend_lint` | TypeScript, ESLint | Types and code rules | Any error |
| | `terraform` | Terraform | Format, validity and [security tests](infrastructure/cluster/tests/cluster.tftest.hcl), for each part | Any failure |
| `test` | `test` | pytest | Backend | A failed test |
| | `frontend_test` | Vitest | Frontend logic | A failed test |
| `security` | `bandit` | Bandit | Unsafe patterns in the Python code | Any finding |
| | `sca` | pip-audit | Known vulnerabilities in Python packages | Any finding |
| | `frontend_sca` | npm audit | Known vulnerabilities in npm packages | HIGH or CRITICAL |
| | `gitleaks` | Gitleaks | Secrets in the whole Git history | Any finding |
| | `config_scan` | Trivy | Unsafe settings in the Dockerfile and Helm chart | HIGH or CRITICAL |
| | `checkov` | Checkov | Unsafe settings in the AWS resources | Any finding that isn't skipped in the code |
| `build` | `docker_build` | Docker | Builds the image, starts it without extra rights and requests two pages | A failed build, or no answer in 30 seconds |
| `container_scan` | `trivy` | Trivy | System and Python packages in the finished image | HIGH or CRITICAL, even without a fix |
| `plan` | `terraform_plan` | Terraform | Shows what would change on AWS, for each part | A plan that can't be made |
| `publish` | `publish` | Skopeo | Sends the scanned image to ECR and compares the digests | A different digest |
| `deploy` | `deploy` | Helm | Waits until every new pod is healthy | Not healthy in 5 minutes: rollback |

`terraform_plan`, `publish` and `deploy` exist only on `main`, and `deploy` is started by hand. The run of 23 December
took about four minutes to publish an image, and 38 seconds to deploy it.

## Security decisions

| Risk | Decision | Where |
|---|---|---|
| A stolen CI key opens the AWS account | No key exists. GitLab proves its identity with a signed token, and the credentials expire | [`.gitlab-ci.yml`](.gitlab-ci.yml) |
| Another branch or project deploys | Every role names this project and `main` exactly. Terraform tests fail if that changes | [`registry`](infrastructure/registry/gitlab_access.tf), [`cluster`](infrastructure/cluster/gitlab_access.tf) |
| The pipeline itself is misused | Three small roles. One can only read. One can push to a single repository, but not delete. One can only find the cluster and change one namespace | [`registry`](infrastructure/registry/gitlab_access.tf), [`cluster`](infrastructure/cluster/gitlab_access.tf) |
| The released image isn't the scanned one | The same file is scanned and published, tags are immutable, and each tag is a commit | [`registry.tf`](infrastructure/registry/registry.tf) |
| Somebody takes over the container | No root user, read-only file system, no Linux capabilities, no access to the Kubernetes API | [`deployment.yaml`](helm/tenon/templates/deployment.yaml) |
| A later change removes those limits | The namespace enforces the `restricted` Pod Security Standard | [`namespace.yaml`](kubernetes/namespace.yaml) |
| A container uses the rights of its node | Instance metadata needs a session token and allows one network hop, which pods can't cross | [`nodes.tf`](infrastructure/cluster/nodes.tf) |
| A package is replaced by another one | Lockfiles with checksums for Python, npm and Terraform | [`requirements.txt`](requirements.txt) |

Checkov rules that don't fit this project are skipped one by one, with the reason next to the
resource.

## Proof

### Pipeline

**Every stage passed on `main`**, from linting to the deployment on EKS
([pipeline](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/-/pipelines/3241316662)).

<!-- Remove this line and the closing one below after adding the file
![Pipeline on main with every stage green](assets/screenshots/pipeline-main.png)
-->

**Merge requests go through the same checks** before they can be merged
([merge request !10](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/-/merge_requests/10)).

<!-- Remove this line and the closing one below after adding the file
![Merge request with a passed pipeline](assets/screenshots/merge-request.png)
-->

**Trivy blocked an image** with 54 HIGH findings. [What happened next](#1-the-scan-blocked-the-first-image)
([pipeline](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/-/pipelines/3235204689)).

<!-- Remove this line and the closing one below after adding the file
![Pipeline stopped by the Trivy image scan](assets/screenshots/trivy-blocked.png)
-->

### Registry and cluster

**Each published image is tagged with its commit** and can't be overwritten.

<!-- Remove this line and the closing one below after adding the file
![Images in ECR, tagged with their commits](assets/screenshots/ecr-images.png)
-->

**The cluster**, created with Terraform.

<!-- Remove this line and the closing one below after adding the file
![The tenon cluster in the EKS console](assets/screenshots/eks-cluster.png)
-->

**Two pods were running**, one on each node, behind a service without an external address.

<!-- Remove this line and the closing one below after adding the file
![Running pods and the internal service](assets/screenshots/pods.png)
-->

**Tenon answered from EKS**, opened with `kubectl port-forward`.

<!-- Remove this line and the closing one below after adding the file
![Tenon opened from the EKS cluster](assets/screenshots/tenon-on-eks.png)
-->

### Security tests on the running cluster

| Test | Result |
|---|---|
| Create a container that may run as root in the namespace | Refused: `violates PodSecurity "restricted:latest"` |
| Ask for the credentials of the node from inside a pod | No answer, the request timed out |
| Write a file in the application folder of a pod | Refused: `Read-only file system` |
| Look for a Kubernetes access token in a pod | None exists |

### Rollback test

I deployed an image tag that doesn't exist, with a limit of 45 seconds, and requested the health page
during the whole update.

| Time (UTC) | Event |
|---|---|
| 22:26:51 | The update starts. Kubernetes adds one new pod and keeps both old ones |
| 22:27:15 | The new pod is in `ImagePullBackOff`. Both old pods are running |
| 22:27:37 | The limit is reached. Helm marks the update as failed and restores revision 1 |

All 117 requests were answered: 82 through port-forward and 35 through the Kubernetes service.

```text
REVISION  STATUS      DESCRIPTION
1         superseded  Install complete
2         failed      Upgrade "tenon" failed: context deadline exceeded
3         deployed    Rollback to 1
```

<!-- Remove this line and the closing one below after adding the file
![Helm history after the rollback](assets/screenshots/helm-history.png)
-->

## Problems solved

### 1. The scan blocked the first image

- **Problem:** Trivy stopped the first image, based on `python:3.14-slim`, in
  [merge request !5](https://gitlab.com/ElrhAhmed/enterprise-devsecops-pipeline/-/merge_requests/5).
  It had 54 HIGH findings.
- **Cause:** 53 of them were in Debian packages, and none of those had a fix. Updating wasn't an option.
- **Solution:** I kept the rule and changed the image. It now uses Alpine, which has fewer system
  packages, and `pip` is removed after the installation.
- **Result:** no HIGH or CRITICAL finding in the scans of 23 December 2026.

### 2. AWS refused the load balancer

- **Problem:** the first deployment reached its limit of five minutes, and Helm removed it.
- **Cause:** the Kubernetes events showed `OperationNotPermitted`. The new AWS account wasn't allowed
  to create load balancers, so the service never got its address.
- **Solution:** the service type became a chart value, with `ClusterIP` as the default. The application
  is opened with `kubectl port-forward`.
- **Result:** the next deployment was healthy after about 15 seconds, and the application isn't exposed to
  the internet.

### 3. A scanner missed an open role

- **Problem:** I opened the publishing role to every branch on purpose, to test the checks. Checkov
  still passed, with 0 failed checks.
- **Cause:** the policy was valid. Only this project knows that `main` should be the only branch.
- **Solution:** [Terraform tests](infrastructure/registry/tests/registry.tftest.hcl) compare the trust
  policy with the exact project and branch, without needing an AWS account.
- **Result:** the same change fails in the first stage: `Something other than the main branch of this
  project could publish.`

## The application: Tenon

Tenon puts Python and Node.js applications in Docker. The backend uses FastAPI, the interface React.

- **New project:** choose a language and services, read the files, and download a small application
  that runs with `docker compose up`.
- **Existing project:** choose its folder. Tenon reads how the project runs and names the file and
  line behind each answer. You correct what is wrong, then download the Docker files.
- **Existing Docker files:** Tenon explains each problem and offers a fix where possible. You see the
  change and can decline it.

It covers Python 2.7 and 3.6 to 3.14, Node.js 8 to 26 (even versions), and PostgreSQL, MySQL and Redis
for local work.

<details>
<summary>What the browser sends, and what is stored</summary>

The browser picks the files that the detection needs: package lists, the first lines of lockfiles,
version files, Docker files and likely entry files. It leaves out `.env` files, keys and credentials,
and removes values that look like passwords from source files. Docker files are sent complete, because
they come back corrected. A password written in one of them is therefore sent too.

The server checks the files again, only parses them, and stores nothing.

</details>

<details>
<summary>Settings and the local build check</summary>

Set these as environment variables or in a `.env` file.

| Name | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Tenon` | The name shown in the interface |
| `LOCAL_PROJECTS` | not set | Turns on the build check for projects in this folder |

With `LOCAL_PROJECTS=/home/me/projects`, a "Build and test" button appears. It copies the project to a
temporary folder, builds the production image, starts it, waits for the health check and measures how
quickly it stops.

This **runs the project's code**. Use it only on your own computer, and never on a server that other
people can reach. The server accepts these requests only through `localhost`.

</details>

## Repository map

```text
.gitlab-ci.yml             The pipeline
Dockerfile                 The image that is scanned and released
compose.yaml               Runs Tenon on your computer
infrastructure/registry/   Terraform: image registry, publishing and reading roles
infrastructure/cluster/    Terraform: network, EKS cluster and deploying role
kubernetes/                The namespace, applied once by an administrator
helm/tenon/                The Helm chart
app/                       Backend, in Python
frontend/                  Interface, in TypeScript
tests/                     Backend tests and sample projects
scripts/                   Refresh the pinned versions that Tenon offers
```

## Run it on your computer

```bash
docker compose up --build
```

Open <http://localhost:8000>. If that port is taken, use `HOST_PORT=8080 docker compose up`.

## Deploy it to AWS

You need an AWS sign-in, Terraform, `kubectl`, Helm, and a GitLab access token in `TF_HTTP_USERNAME`
and `TF_HTTP_PASSWORD` for the Terraform state. For your own copy, change the project path in both
`variables.tf` files and the state address in both `versions.tf` files.

**1. Create the registry, once.**

```bash
cd infrastructure/registry
terraform init
terraform apply
```

**2. Create the cluster and the namespace.**

```bash
cd ../cluster
terraform init
terraform apply
aws eks update-kubeconfig --region eu-west-3 --name tenon
kubectl apply -f ../../kubernetes/namespace.yaml
```

**3. Save the Terraform outputs** as protected CI/CD variables in GitLab.

| Variable | Output |
|---|---|
| `ECR_REPOSITORY` | `repository_url`, from the registry |
| `AWS_ROLE_ARN` | `publisher_role_arn`, from the registry |
| `AWS_PLAN_ROLE_ARN` | `planner_role_arn`, from the registry. Without it, the plan job is left out |
| `AWS_DEPLOY_ROLE_ARN` | `deployer_role_arn`, from the cluster |

Add your account number as a masked variable too, such as `AWS_ACCOUNT_ID`. GitLab then hides it in the
job logs.

**4. Deploy.** Start the `deploy` job in a pipeline of `main`, then open <http://localhost:8080>:

```bash
kubectl port-forward service/tenon 8080:80 --namespace tenon
```

**5. Delete the cluster.** Remove the application first, and keep the registry:

```bash
helm uninstall tenon --namespace tenon --wait
terraform destroy
```

### Cost

AWS list prices in Paris, before tax, checked on 23 December 2026:

| Part | Price per hour |
|---|---|
| EKS control plane | $0.100 |
| 2 `t3.small` nodes | $0.047 |
| 2 public IPv4 addresses | $0.010 |
| 2 disks of 20 GB | $0.005 |
| **Total** | **About $0.16, or $3.90 a day** |

Logs and stored images add a small amount. Without the cluster, only the images remain.

## Limits

This is a demonstration, not a production platform. What I would change for production:

| Today | For production |
|---|---|
| One cluster, created for tests | A separate staging environment before production |
| No public address | A load balancer with a domain name and TLS |
| Nodes in public subnets, to avoid the cost of a NAT gateway | Private subnets |
| The Kubernetes API can be reached from the internet, with an AWS identity | A private address, with runners in the same network |
| An administrator applies the Terraform plan | The pipeline applies it after an approval, with a role that can't extend its own rights |
| Health checks only | Metrics, central logs and alerts |
| Checks before the release | Also a scan of the running application, and new scans of published images |

## Develop

You need Python 3.14 and Node.js 22.12 or later.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn app.main:app --reload
```

Open <http://localhost:8000>. `npm run dev` in `frontend/` starts a development server for the
interface.

| Check | Command |
|---|---|
| Backend | `.venv/bin/python -m pytest` |
| Backend with real containers, which takes some minutes | `.venv/bin/python -m pytest -m docker` |
| Frontend | `npm test`, `npm run lint` and `npm run build` in `frontend/` |
| Browser | `npm run e2e` in `frontend/`, after a build. It needs Chrome |
| Terraform | `terraform init -backend=false` and `terraform test` in each folder of `infrastructure/` |

<details>
<summary>Refresh the pinned versions</summary>

```bash
python scripts/update_images.py          # base images and support dates
python -m scripts.update_locks           # lockfiles of new projects, needs uv and npm
```

Tenon's own Python packages are listed in `requirements.in` and `requirements-dev.in`. After a change
there, run the command at the top of `requirements.txt` and `requirements-dev.txt`.

</details>

## Licence

[Apache License 2.0](LICENSE). The fonts have their own licences in
[`frontend/public/licenses/`](frontend/public/licenses).
