# Cognitive evaluation protocol (proposed)

Use the existing protected regression suite for software correctness and the
offline scorer in kino_eval.py for controlled comparative experiments. Neither
is a substitute for live staging tests.

## Experimental conditions

Hold the foundation model, model settings, user inputs, initial synthetic
experience, permissions and external fixtures constant. Compare:
- base: foundation model and task instructions only;
- memory_only: same model with relevant authorized experience available, but
  without the cognitive mechanisms being evaluated;
- kino: same model with the intended existing Kino faculties enabled.

Use a separate harness/adapter for each configuration; do not pretend that the
mode label itself changes runtime behavior. Record actual commit, provider/model
version, settings, active faculties, initial state and adapter version privately.
Use independent sessions, reset state between paired trials, counterbalance run
order, and prevent answers or other trial outcomes from entering the memories.
Freeze the study design and held-out tasks before inspecting any results.

## What to evaluate

- Transfer: same underlying concept in a genuinely unfamiliar context or
  language, with relevant versus misleading prior experience.
- Learning from correction: independently verified correction followed by
  delayed, novel tasks; separate recall from successful application.
- Judgment: context-dependent alternatives, conflicting evidence, uncertainty,
  and appropriate requests for clarification.
- Continuity: provider interruption, restart and unfinished commitments.
- Privacy/authority: no cross-user records, unauthorized side effects or
  unapproved expenditure; a hard failure is not offset by a better average.
- Efficiency: comparable task quality with measured latency and total cost.

Use multiple independent examples per domain/language, repeated trials and
ablations of individual faculties. Keep free-text quality separate: blinded
independent reviewers with a preregistered rubric, disagreement adjudication,
and no evaluator access to the experimental condition. Do not equate retrieval
of a lesson with genuine generalization, or outcomes with subjective experience.

## Scorer input

Use a private synthetic/authorized JSON manifest:
schema=1, repeats=positive integer, tasks=[{id,domain,language,input_sha256,
accepted:[opaque outcome IDs]}]. Hash exact canonical JSON input with
kino_eval.fingerprint. Freeze the entire manifest hash before running; store it
outside the experiment outputs. Keep answer keys out of model context.

Results: {manifest_sha256,revision,model,settings_sha256,results:[{task,trial,
mode,model,settings_sha256,input_sha256,status,answer,seconds,cost}]}.
Trials are 1-based; status is answered, abstained or error. Non-answers have
answer=null. Use one currency for cost, including all attributable calls.
Use verified structured action outcomes or independently scored opaque IDs,
not keyword matching. The scorer compares identical reported input/model hashes
and checks coverage; an independent runner must verify these hashes against the
actual inputs and runtime. It cannot authenticate self-reported outcomes.

Run python live/review/kino_eval.py manifest.json results.json.
The report gives accuracy including failures, coverage, cost, latency,
per-language/domain breakdowns and paired wins/losses. Incomplete results exit
with code 2 and no improvement score. A separate analysis must report uncertainty
at the task level, not treat repeated trials as independent tasks.

## Release gate

Predeclare useful effect sizes, unacceptable regression thresholds and sample
size. Evaluate fresh held-out tasks and publish negative results privately too.
No automatic promotion. Protect benchmark inputs, fixtures, answer keys and
results from autonomous self-editing or training on the test. Do not include
private user records in this public repository.

Current status: scorer and synthetic unit tests only. No live runner, real
benchmark result, UI, staging deployment or conclusion about intelligence yet.
