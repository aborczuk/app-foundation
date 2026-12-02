# Final implementation acceptance

On December 1, 2026, all three feature-local acceptance suites passed against the self-hosted Langfuse project at `http://127.0.0.1:3000/project/codex-sessions`. The combined guarded run passed **10 checks with zero skips** in 12.31 seconds. Its log is `.speckit/test-logs/pytest-20261201T201419Z.log`.

After T013 closed, the final implementation gate reran all three suites. It passed 10 checks with zero skips in 11.07 seconds and recorded `implementation_completed`. The final gate log is `.speckit/test-logs/pytest-20261201T201641Z.log`.

| Story | Checks | Private evidence |
| --- | ---: | --- |
| Everyday sessions | 5 | CLI initial `85bbe252af754c941e3f54e49f5d2600` and resumed `8635b804e863b41eb391219f7f124f94`. Desktop initial `52609b64c3733967bcea388c5e13fd5a` and resumed `5ecb48dd8d11372dfcd53e0591a117ea`. |
| Dashboard and workflow diagnosis | 3 | Dashboard `cmx4vc8s20005pi07ivk7grdq` and failed tasking trace `4c95ed9252f92cf1470d575954a24341` for `run_20261201T185559Z_067:tasking`. |
| Harbor comparison | 2 | Run `067-2d9fe2ab7bd444f2a76ba29f9a2010aa` with baseline trace `00dc0eef3ee51ad43c039da479a30b3f` and foundation trace `b1cd58180c80e842cd53f7b0e9f4fcf5`. Both verifiers passed. Replay retained 41 distinct observation rows and four verifier scores. |

Story 2 verified the same dashboard ID and workflow trace before and after restarting the Compose web and worker services. The failed workflow's name, duration, and exit outcome are available inside the captured tool result. [Dashboard](http://127.0.0.1:3000/project/codex-sessions/dashboards/cmx4vc8s20005pi07ivk7grdq) · [Story 2 restart evidence](acceptance-us2.md)

The retained benchmark comparison is `.speckit/runtime/implement/067/benchmark-runs/067-2d9fe2ab7bd444f2a76ba29f9a2010aa/price-total-baseline-vs-foundation.html`. Both private benchmark traces include the recorded prompt, final response, shell and MCP arguments and results, and the score for each profile. [Story 3 evidence](acceptance-us3.md)

The two isolated Desktop rollouts lacked separate prompt records. The ordinary acceptance turns did not exercise attachments or subagents. Benchmark model intervals estimate elapsed time between recorded events. Provider inference and internal thinking time were unavailable. [Story 1 evidence](acceptance-us1.md#live-story-acceptance)

## Post-acceptance benchmark runtime hardening (December 2, 2026)

Follow-up Run7 work hardened the Harbor environment used to compare profiles. The benchmark image now layers a pinned Foundation runtime and warmed Semble index onto the same task image used by both profiles. `runtime_root` is separate from the task checkout, the adapter points `UV_PROJECT_ENVIRONMENT` at the Foundation runtime's preinstalled environment, and preflight fails before launch if required runtime files are missing. The adapter also forwards the explicitly authorized Codex login path. `AGENTS.md` and [benchmark execution guidance](../../docs/benchmark-execution.md) now document those paths, the 80-line inclusive source window, and the `pytest_guard show --log <path>` form.

Run7 used Luna High for both profiles on the Ansible `combine-vars` task. Both trials passed their verifier (exit code 0; one pass each). Three tool failures were recorded: one source-window guard rejection for a request exceeding the inclusive 80-line bound; one expected red test during test-driven development, followed by a passing focused test and final 17-test run; and one diagnostic command using the wrong positional syntax for `pytest_guard show`, corrected in the instructions. The test, Ruff, Pyright, and Python docstring checks for the runtime hardening passed.

The paired-run manifest still reports `success: false` because Langfuse export was not configured in that environment. This is separate from the two successful trial/verifier outcomes. Run7 is diagnostic benchmark evidence, not a replacement for the matched `price-total` live acceptance evidence above. Its local artifacts are under `/private/tmp/benchmark-pairs/ansible-luna-high-20261202-run7/` and are not committed.
