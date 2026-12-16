// Intermediate replies: the short lines of ordinary text an agent writes while it works, as the coding agents
// in use do (Codex, Claude Code). The models write none unless the prompt asks, and then a scheduler has
// nothing to read of a thread at work but its
// tool calls. Asking for them is a setting of the process, the same for the single agent and the threads,
// and the command line asks unless told not to: level 3 of a node keeps them, so the log shows how a node went.
//
// The wording encourages them at the moments that matter and does not ask for one per step. Asked for one
// "before each step", a model writes one with nearly every call. The prompts this follows ask for less: Codex for a
// line before a larger piece of work and at a finding, related calls grouped, none for a routine read;
// Anthropic's guidance for one line before the first call and then only at a finding or a change of course.

/** Whether the single agent and the threads are asked for intermediate replies. Fixed for the life of the process. */
export type IntermediateReplies = "off" | "on";

/** What the prompt says to an agent that is asked for them. */
export const INTERMEDIATE_REPLIES_RULE =
	"While you work, write a short line of ordinary text now and then, in the same message as tool calls: one before you start, saying what you are about to do, and one whenever you find something that matters or change course. Routine calls need none, and many calls may pass between two lines.";
