// Workspaces: which copy of the files a thread works on (proposal 3.6, harness_design.md 3.7). There is the
// shared copy, the directory the process was started in, and copies opened beside it so that threads can
// change files at the same time. A copy is a git worktree on a branch of its own, with the files git ignores
// copied in from the shared copy; handing its changes back to the shared copy is ordinary git work a thread does.

import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync } from "node:fs";
import { isAbsolute, join, relative, resolve } from "node:path";
import { SHARED_WORKSPACE } from "../store/process-view.ts";

/**
 * How the files are laid out for the threads of a process: a git checkout with worktrees beside it, one
 * directory without git, or several tasks with a container each (no workspaces then; the tools name the task).
 */
export type FilesLayout = "worktrees" | "one_copy" | "task_containers";

/** The copies of the files a process has. */
export interface Workspaces {
	/** False when the shared copy is not a git checkout: there is no other copy, and nothing keeps threads apart. */
	readonly isolated: boolean;
	/** The directory of a workspace. One that does not exist (new, or removed after its changes were handed back) is checked out from the shared copy's last commit. */
	ensure(name: string): string;
	/** The branch a workspace is on; undefined for the shared copy and without git. */
	branch(name: string): string | undefined;
	/** The commit the workspace is at; undefined without git. */
	head(name: string): string | undefined;
	/** Whether a workspace beside the shared one exists and holds changes the shared copy does not have. */
	hasUnmerged(name: string): boolean;
	/** Remove a workspace's directory and branch. */
	remove(name: string): void;
}

export interface WorkspacesOptions {
	/** The shared copy. */
	cwd: string;
	/** Where the other copies are checked out. */
	root: string;
	/** Sets this process's branches apart from another process's on the same repository. */
	processId: string;
}

/** Open the workspaces of a process: git worktrees when `cwd` is in a git checkout, the one shared copy otherwise. */
export function openWorkspaces(options: WorkspacesOptions): Workspaces {
	const inside = git(options.cwd, ["rev-parse", "--is-inside-work-tree"]);
	// A checkout without a commit has nothing a worktree could start from.
	if (inside !== "true" || git(options.cwd, ["rev-parse", "--verify", "HEAD"]) === undefined) {
		return new SharedCopy(options.cwd);
	}
	return new GitWorktrees(options);
}

class SharedCopy implements Workspaces {
	readonly isolated = false;
	private readonly cwd: string;

	constructor(cwd: string) {
		this.cwd = cwd;
	}

	ensure(): string {
		return this.cwd;
	}

	branch(): undefined {
		return undefined;
	}

	head(): undefined {
		return undefined;
	}

	hasUnmerged(): boolean {
		return false;
	}

	remove(): void {}
}

class GitWorktrees implements Workspaces {
	readonly isolated = true;
	private readonly options: WorkspacesOptions;
	/** The path from the repository's top to `cwd`: a worktree is a whole checkout, the thread works in the same place inside it. */
	private readonly prefix: string;
	/** The top of the shared copy's checkout, where its ignored files are listed from. */
	private readonly sharedTop: string;

	constructor(options: WorkspacesOptions) {
		this.options = options;
		this.prefix = git(options.cwd, ["rev-parse", "--show-prefix"]) ?? "";
		this.sharedTop = git(options.cwd, ["rev-parse", "--show-toplevel"]) ?? options.cwd;
	}

	ensure(name: string): string {
		if (name === SHARED_WORKSPACE) return this.options.cwd;
		const top = this.top(name);
		if (!existsSync(top)) {
			mkdirSync(this.options.root, { recursive: true });
			// -B: a branch left behind by a removed workspace starts again from the shared copy.
			gitOrThrow(this.options.cwd, ["worktree", "add", "-B", this.branchName(name), top, "HEAD"]);
			this.copyIgnoredFiles(top);
		}
		return join(top, this.prefix);
	}

	// A fresh checkout lacks what git ignores: installed dependencies and build output. Without them a thread
	// cannot build or run tests in its workspace, so they are copied over. Files that are neither committed nor
	// ignored are work in progress in the shared copy and stay there.
	private copyIgnoredFiles(top: string): void {
		const listed = git(this.sharedTop, [
			"ls-files",
			"--others",
			"--ignored",
			"--exclude-standard",
			"--directory",
			"-z",
		]);
		const root = resolve(this.options.root);
		for (const path of (listed ?? "").split("\0")) {
			if (path.length === 0) continue;
			const source = resolve(this.sharedTop, path);
			// The workspaces themselves may lie inside the shared copy, ignored: they are never copied into each other.
			if (contains(source, root) || contains(root, source)) continue;
			try {
				cpSync(source, join(top, path), { recursive: true, verbatimSymlinks: true });
			} catch {
				// A file that cannot be copied (a socket, a lock held elsewhere) is left out: the thread can rebuild it.
			}
		}
	}

	branch(name: string): string | undefined {
		return name === SHARED_WORKSPACE ? undefined : this.branchName(name);
	}

	head(name: string): string | undefined {
		const dir = name === SHARED_WORKSPACE ? this.options.cwd : this.top(name);
		return existsSync(dir) ? git(dir, ["rev-parse", "HEAD"]) : undefined;
	}

	hasUnmerged(name: string): boolean {
		const top = this.top(name);
		if (name === SHARED_WORKSPACE || !existsSync(top)) return false;
		if ((git(top, ["status", "--porcelain"]) ?? "").length > 0) return true;
		const shared = git(this.options.cwd, ["rev-parse", "HEAD"]);
		// Exit code 1 (undefined here) means the workspace has commits the shared copy lacks.
		return shared === undefined || git(top, ["merge-base", "--is-ancestor", "HEAD", shared]) === undefined;
	}

	remove(name: string): void {
		if (name === SHARED_WORKSPACE) return;
		git(this.options.cwd, ["worktree", "remove", "--force", this.top(name)]);
		git(this.options.cwd, ["branch", "-D", this.branchName(name)]);
	}

	private top(name: string): string {
		return join(this.options.root, name);
	}

	private branchName(name: string): string {
		return `polyact-${this.options.processId.slice(0, 8)}/${name}`;
	}
}

// Whether `path` is `dir` or lies inside it.
function contains(dir: string, path: string): boolean {
	const fromDir = relative(dir, path);
	return fromDir === "" || (!fromDir.startsWith("..") && !isAbsolute(fromDir));
}

// Runs git and returns its trimmed output, or undefined when it exits with an error.
function git(cwd: string, args: string[]): string | undefined {
	try {
		return execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
	} catch {
		return undefined;
	}
}

function gitOrThrow(cwd: string, args: string[]): string {
	return execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim();
}
