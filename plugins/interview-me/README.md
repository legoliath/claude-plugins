# interview-me

When you ask for it ("interview me", "grill me", `/interview-me`), Claude interviews you one
question at a time, each with its own guess attached, until it can predict your answers to its
next three questions. It then restates your intent (outcome, user, why now, success,
constraint, out of scope) and waits for an explicit yes before anything gets built.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install interview-me@legoliath
```

This version only runs on explicit request; it never starts an interview on its own for a vague
ask. The worked example, common rationalizations, red flags and checklist live in
`skills/interview-me/references/details.md`, loaded only when needed.

## Credit

Adapted from the `interview-me` skill in
[addyosmani/agent-skills](https://github.com/addyosmani/agent-skills/tree/main/skills/interview-me)
by Addy Osmani, released under the MIT License. Changes: explicit-request-only trigger, and the
long sections moved to a reference file. The upstream copyright and license notice are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
