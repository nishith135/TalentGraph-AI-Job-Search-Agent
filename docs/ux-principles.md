# Universal UX principles

These principles apply to every new interface and workflow in TalentGraph and future projects unless explicitly overridden.

## Clarity and memory

- Put labels above inputs. Placeholder text is supplemental, never the label.
- Keep the primary action in a stable location so repeated use builds thumb memory.
- Keep line length readable and reduce unnecessary choices.
- Make selected states obvious with a check mark and border treatment, not color alone.
- Explain disabled controls next to the control and say what unlocks them.

## Flow and recovery

- Show progress in multi-step flows as “Step N of M” and name the current task.
- Preserve scroll position and restore the exact position when the user returns.
- Make errors explain both the problem and the fix. “Enter a valid email” is better than “Invalid input.”
- Keep destructive actions separate from save and continue actions.
- Use empty states to teach the next action instead of only saying that nothing exists.

## Feedback and motion

- Make success specific and visible. Expand or update the same element so the eye does not lose it.
- Prefer purposeful motion with reduced-motion fallbacks.
- Use soft morphs over hard swaps, resistance over abrupt stops, and reveals with mass over isolated fades.
- Stage focus so every element is not loud at once.
- Animate less frequently used moments more than frequently repeated actions.
- Aim for interaction feedback under 400 milliseconds where practical.

## Ergonomics

- Prefer large, nearby targets over small, distant targets.
- Reduce choices when they slow the decision.
- Keep the next action close to the evidence that enables it.
