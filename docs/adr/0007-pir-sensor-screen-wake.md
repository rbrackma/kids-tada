# ADR-0007: PIR Sensor for Screen Wake

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [03-functional-spec.md](../mindmap/03-functional-spec.md)

## Context

The screen should go dark when no one is present (prevent burn-in, save power). It should wake automatically when a child approaches. The solution must be simple and cheap for a home project.

Options considered:
- mmWave radar (detects stationary presence, more expensive)
- PIR (detects motion, cheap and ubiquitous)
- Manual wake via touch (poor UX)

No NFC is used anywhere in this project.

## Decision

A passive infrared (PIR) sensor connected to the Raspberry Pi GPIO detects motion and wakes the screen. After 60 seconds of no detected motion, the screen turns off via DPMS.

Recommended module: HC-SR501 on GPIO pin 18 (BCM).

## Consequences

- Simple, cheap hardware (~€5), widely available, zero driver complexity.
- Screen wake is not child-specific — any motion wakes it, which is the intended behavior.
- PIR cannot detect a stationary person; this is acceptable (children standing still in front of the screen will have just been moving).
- Screen turns on before the child finishes approaching, giving a responsive feel.
- mmWave can replace PIR in a future iteration with no software changes beyond the GPIO pin configuration.
