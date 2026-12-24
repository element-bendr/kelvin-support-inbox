# Context Management Reference

## Core rule

Load the minimum context required to execute the current stage safely.

## Progressive loading

Use this order:

1. global operating policy;
2. root context router;
3. current handoff;
4. active stage contract;
5. stable references explicitly named by the stage;
6. current working artifacts.

Do not preload historical stages, rejected approaches, or unrelated archive material.

## Fresh-context triggers

Prefer a fresh bounded context when:

- the task crosses a major stage boundary;
- canonical decisions changed;
- several rejected approaches remain in active context;
- exact state is uncertain after compaction;
- a different model is delegated bounded work.

## Handoff principle

A handoff is a state checkpoint, not a transcript summary.

It should preserve:

- goal;
- completed work;
- canonical decisions;
- relevant commits/files;
- validation state;
- blockers;
- closed decisions;
- next atomic action.

## Closed decisions

Explicitly record decisions that should not be reopened without new evidence. This prevents older exploratory alternatives from re-entering implementation context.

## Research stopping rule

Research terminates when the named decision questions are answered and no material contradiction remains.

New research requires a named unresolved question.
