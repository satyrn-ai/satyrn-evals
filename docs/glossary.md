# Glossary

This file defines project-specific or potentially ambiguous terms used across
Satyrn Evals documentation.

## Engine adapter

Code that connects an eval engine to the shared Satyrn task and trial contract.
The adapter converts engine-native inputs and results. It does not put
engine-specific types in the public contract.

## Exploratory screen

An informal eval run that explores an idea or direction. It needs a short
research note, needs no [preregistration](#preregistration), and cannot
support a comparative claim or product decision.

## PR review loop

A bounded set of fresh reviews and fixes on an open pull request. It records
every finding and its outcome in the pull request description.

## Preregistration

A written record of the arms, run count, measurements, and decision rule saved
before a decision-making eval run starts.

## Public trial record

The engine-independent JSON result for one eval trial. It records the task, the
agent, the status, the expected checks, the layout changes, the artifact
references, and the timing.
