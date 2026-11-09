# Enterprise DevSecOps Pipeline — Architecture

## 1. Project Objective

Build a secure CI/CD pipeline for a Python API using
GitLab CI, Docker, AWS ECR, Jenkins, Terraform,
Kubernetes, and Helm.

The project follows DevSecOps principles by integrating
security verification throughout the software delivery lifecycle.

## 2. Target Architecture

```mermaid
flowchart TD
    A["Developer"] -->|"Git Push / Merge Request"| B["GitLab Repository"]

    B --> C["GitLab CI"]

    subgraph CI["Continuous Integration — GitLab"]
        C --> D["Lint + pytest"]
        D --> E["Bandit / SAST"]
        E --> F["pip-audit / SCA"]
        F --> G["Gitleaks"]
        G --> H["Docker Build + Trivy"]
    end

    H -->|"Security gates passed"| I["AWS ECR — Approved Image"]
    H -->|"Security gate failed"| X["Release Blocked"]

    I -->|"Approved Image SHA / Digest"| J["Jenkins"]

    subgraph CD["Infrastructure and Deployment — Jenkins"]
        J --> K["Terraform Validate + Checkov"]
        K --> L["Terraform Plan"]
        L --> M{"Human Approval"}
        M -->|"Rejected"| Y["Infrastructure Change Blocked"]
        M -->|"Approved"| N["Terraform Apply"]
        N --> O["Helm Deployment"]
    end

    O --> P["Kubernetes — kind / EKS"]
    P --> Q["Health Verification"]
    Q -->|"Failure"| R["Rollback"]
    Q -->|"Success"| S["Healthy Release"]
```

## 3. Responsibility Separation

| Component | Responsibility |
|---|---|
| GitLab | Source code management |
| GitLab CI | Application validation and security gates |
| Docker | Container image packaging |
| AWS ECR | Approved container image registry |
| Jenkins | Infrastructure and deployment orchestration |
| Terraform | Infrastructure as Code |
| Checkov | Infrastructure security scanning |
| Kubernetes | Container orchestration |
| Helm | Application release management |

## 4. Security Principles

- Least-privilege access.
- No credentials committed to Git.
- Prefer temporary AWS credentials through OIDC and STS.
- Block releases that fail mandatory security gates.
- Require approval before infrastructure changes.
- Track approved container image SHA and digest.
- Verify Kubernetes health, RBAC, and rollback.
- Use local kind before considering paid AWS EKS.

## 5. Implementation Status

This document describes the planned target architecture.

Implementation and verification are pending.