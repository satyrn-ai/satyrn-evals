# What is Satyrn Evals?

People use agents for their work and try changes to the agents or their skills.
They cannot tell if a change made a difference. Satyrn Evals exists to give
them evidence in place of opinion.

Satyrn Evals is based on [Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/).

The project builds a culture of evidence and a community that learns eval
engineering. Members use the skill in their careers and share findings,
pathologies, and remedies. The work feeds findings into Satyrn model
fine-tuning and the agent harness. To do this, the project aims for a
lightweight eval system that captures how people work and the problems in
their own frameworks and custom code. A posted benchmark score alone is not
evidence that another person can inspect.

## What it measures

The measurements surface pathologies. A pathology is a failure shape in which
the agent and the model get stuck, do the wrong thing, or take too long. The
measurements must be easy to collect, repeatable, useful, and trustworthy.
The evidence does not rank models or form a leaderboard.

The second measurement is performance. Satyrn Evals can be a reliable
"shootout" for model and hardware combinations.

## How retained evidence works

Retained evidence stays with the work so that another person can inspect it
and trust it. A case comes from real work. Approved cases run under controlled
and repeatable conditions, and each trial writes a public record that is the
authority for the result. The project aims to make evidence collection an
engineering discipline and to make evidence findable and shareable.

The development process holds the
[evidence rules](sdd.md#research-and-eval-evidence). The repository contains
the eval harness and the first case.

## What it does not yet do

Satyrn Evals is an early preview of the smallest first step into the idea. It
does not yet provide a published package or a supported user workflow. The
repository contains the eval harness and the first case. The evidence is not a
model leaderboard.

## Who it is for

Contributors are the current audience. They build the eval system in
`satyrn-evals`, `satyrn-agent`, and `satyrn-models`, and they use its work in
their own projects.

Evaluators are Python users who build agent work such as skills with Pi, Pax,
or Satyrn Agent. They want a reliable way to capture and measure their
workflow. The project will give them a lightweight way to collect that
evidence. The site will add role pages for evaluators later.

Developers are Python users who do not do evals but want to see the results.
They benefit from the work of evaluators.
