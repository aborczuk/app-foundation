# Fixed SWE-bench Verified tasks

These three Harbor task bundles are fixed, public SWE-bench Verified tasks. The
directory names are stable difficulty aliases; they do not select a random task.
Each task bundle is pinned to Harbor revision 2 and retains its original task
name, verifier, and environment definition.

| Alias | Harbor task | Human effort label | Issue |
| --- | --- | --- | --- |
| `easy` | `swe-bench/django__django-14493@2` | `<15 min fix` | ManifestStaticFilesStorage crashes with `max_post_process_passes = 0` |
| `medium` | `swe-bench/django__django-11790@2` | `15 min - 1 hour` | AuthenticationForm username field omits its maxlength HTML attribute |
| `hard` | `swe-bench/django__django-13212@2` | `1-4 hours` | Make validators include the provided value in ValidationError |

The effort bands are the original SWE-bench Verified human estimates, not a
promise about agent runtime. The public Harbor dataset is the source of the
task bundles: <https://hub.harborframework.com/orgs/swe-bench/datasets/swe-bench-verified/latest/tasks>.

The task bundles include the complete public task data: instructions, pinned
environment definition, and verifier. Foundation paired runs also require a
locally built image containing the pinned Codex/Foundation runtime, warmed
Semble and CodeGraph indexes for that task's `/testbed` checkout, and pytest
8.4.2 in the task's Python interpreter for Foundation's guarded test workflow.
Baseline and Foundation use the same image. Images are not stored in Git. Each
bundle pins its expected local image tag in `task.toml`; build that image locally
before running that tier.

After building the indexed image described in `../../docs/benchmark-execution.md`,
add the pinned pytest layer. For example:

```sh
docker build --platform linux/amd64 --file config/benchmark-pytest.Dockerfile \
  --build-arg TASK_IMAGE=swebench-easy-indexed:harbor-r2 \
  --tag swebench-easy-indexed-pytest:harbor-r2 config
```

Use the matching `medium` or `hard` image name for those task bundles.

After building the image layers described in `../../docs/benchmark-execution.md`, run
the paired benchmark for a tier with:

Pass the existing local Langfuse env file. The runner derives the project page
from its configured project ID and verifies/builds the pinned Codex tracing
bundle during preflight, before starting the benchmark trials.

```sh
uv run --no-sync benchmark-pair-run \
  --config config/benchmark_profiles.example.yaml \
  --task benchmarks/swebench-verified/easy \
  --output-dir ./benchmark-runs \
  --run-id swebench-easy \
  --env-file /path/to/app-foundation/config/langfuse/.env.local
```

Change `easy` to `medium` or `hard` after building and pinning that tier's
indexed image. To refresh a bundle from Harbor, download the exact task revision
and replace the matching directory; do not use the moving `latest` reference.
