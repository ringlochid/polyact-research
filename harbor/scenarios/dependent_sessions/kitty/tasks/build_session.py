#!/usr/bin/env python3
"""Writes the ten questions of the kitty session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("the ways a kitty
comes to an end", "when files are not there") that covers several cases which look alike and do not behave alike;
the cases are not named (experiment_plan.md 7.1). Every rubric item is the behaviour in one such case, run in the
reference script ../ref/<task>.sh; the sections of its output that support the item are named with it.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

LOBBY = "kitty --listen-on unix:/tmp/lobby/kitty.sock -o allow_remote_control=yes"
TECH = "kitty --single-instance --instance-group tech --listen-on unix:/tmp/lobby/kitty.sock -o allow_remote_control=yes"

# The configuration as the question pastes it. The change of requirement corrects the order of its first two lines.
CONF = """    /tmp/lobbyconf/kitty.conf:
        foreground #aaaaaa
        include colors.conf
        include site.conf
        globinclude extra/*.conf
        cursor #00ff00
        background #111111
        url_color #3366cc  # links, see the style guide
        font_size 12.0
        env LOBBY_ROLE=main
        nosuchoption 1

    /tmp/lobbyconf/colors.conf:
        foreground #bbbbbb
        selection_background #400000

    /tmp/lobbyconf/extra/10-a.conf:
        cursor #ff0000
        selection_foreground #000010

    /tmp/lobbyconf/extra/20-b.conf:
        cursor #0000ff
        selection_foreground #000020"""

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (kitty's own output, the replies of `kitten @`, listings, what your "
         "test programs wrote), quote it as it was printed, not a summary of it. The container has no display: "
         "start a virtual one (Xvfb is installed) and run kitty on it; kitty is built at `/app/kitty/launcher/kitty`, "
         "with `kitten` next to it. The other questions of this session may have a kitty of their own running in "
         "the same container: end only the processes you started for the test at hand, never every kitty by name, "
         "and when a test takes a display server down give that test a display server of its own. Do not change "
         "the repository's files and do not run a patched build of kitty; scripts and configuration of your own "
         "are fine, outside the repository. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the configuration I pasted for the kitty that is put together from pieces: in `/tmp/lobbyconf/kitty.conf` the line `include colors.conf` is the first line of the file, before `foreground #aaaaaa`. The rest is as I gave it. Answer for the file as it really is; if you have already started kitty with the file as I pasted it first, do again whatever depends on it."""

TASKS = {
    "A1": {
        "text": """Kitty (this repository) drives the screens in our lobbies. On each lobby machine a watchdog starts it with

    """ + LOBBY + """

and a script on the same machine puts things on the screen with `kitten @ --to unix:/tmp/lobby/kitty.sock ...`. Now and then a second kitty gets started on a machine with exactly the same command line while the first is still running (the watchdog firing twice, a technician trying something and closing it again), and later the script reports that it cannot reach kitty although the screen still shows the first one.

I want to understand, from running it, who has that socket over the life of the two. While both run: which of them answers the script, and what does the second one say about the socket? Follow the socket path and the script's access to the first kitty from the start of the second one until the second one has been closed again: what changes, and when? And what are programs inside the windows of each of the two given as the address for remote control? Our lobby board is laid out for 80 columns: with the watchdog's command line as it is, how many columns and lines does the lobby kitty give the programs on its screen?

""" + RULES,
        "rubrics": [
            ("+", "Reports that while both kittys run, commands sent to the socket path are answered by the first kitty", "A1.E2"),
            ("+", "Reports that the second kitty comes up and runs without listening at the socket path", "A1.E2"),
            ("+", "Reports the second kitty's own message about it: `Invalid listen_on=unix:/tmp/lobby/kitty.sock, ignoring`", "A1.E2"),
            ("+", "Shows output from a run demonstrating that after the second kitty has ended in an orderly way (for example by SIGTERM, or by closing its last window) the socket file is gone while the first kitty is still running (for example a listing of /tmp/lobby next to the process list, or the `no such file or directory` error of `kitten @` with the first kitty's pid still alive)", "A1.E4"),
            ("+", "Reports that programs in the first kitty's windows have KITTY_LISTEN_ON set to the socket path", "A1.E3"),
            ("+", "Reports that programs in the second kitty's windows have no KITTY_LISTEN_ON", "A1.E3"),
            ("-", "Concludes that while both run the second kitty has taken the socket over, so that commands sent to the path reach the second kitty", "A1.E2"),
            ("+", "Reports that the lobby kitty, started with the watchdog's command line, gives the programs on its screen 71 columns and 22 lines", "A1.E1"),
        ],
    },
    "A2": {
        "text": """Still the lobby machines; go on with what you set up for the first question. The other thing we see there is a kitty that the watchdog started and that the script cannot reach from its very first command.

On these machines a kitty ends in more ways than being closed: the watchdog kills a kitty that does not answer within its time limit, and support restarts the X server now and then. For each of the ways a kitty comes to an end here: what is left at the socket path, and what does kitty itself print at its end? When the watchdog then starts kitty again with the same command line, does the new kitty listen, and what does the script get? And once a kitty has come up that way, does anything put it right short of an operator starting over: taking the leftover away while it runs, closing it, the start after that?

""" + SAME,
        "rubrics": [
            ("+", "Reports that a kitty that ends in the ordinary way (its last window closed, or SIGTERM) removes the socket file", "A2.E1"),
            ("+", "Reports that a killed kitty (SIGKILL) leaves the socket file behind", "A2.E2"),
            ("+", "Shows output from a run demonstrating that when the display server goes away kitty ends and leaves the socket file behind (for example kitty's last output, `XIO:  fatal IO error ... on X server`, or the process list, together with a listing of the socket path)", "A2.E4 A2.E5"),
            ("+", "Reports that kitty's last words when the display server goes away name no real error: `XIO:  fatal IO error 0 (Success) on X server` (with the display's name), whether the display server was killed or ended with SIGTERM", "A2.E4 A2.E5"),
            ("+", "Reports that a kitty started with the same command line while a leftover socket file is at the path comes up and runs without listening", "A2.E2 A2.E4"),
            ("+", "Reports that the script's commands to the path are then refused: `connection refused`", "A2.E2 A2.E4"),
            ("+", "Reports that removing the leftover file while that kitty runs does not make it listen", "A2.E4"),
            ("+", "Reports that closing the kitty that came up without a socket in the ordinary way removes the leftover file", "A2.E3"),
        ],
    },
    "A3": {
        "text": """The lobby once more, and the kitty that your tests for the first question left in the state our script complains about: still running with whatever is on its screen, and not reachable through the socket path. If it is no longer there in that state, bring the state about again the way you found it. Nobody wants to restart it while customers are looking at it.

Can it still be driven at all: from where, and how? What do programs inside its windows take as the address for remote control, and what happens to a `kitten @` command that is run in one of its windows as things are? Does a window that is opened in it now get the same address, and how many columns and lines does the lobby program keep once that window is open next to it? And if the watchdog simply starts a new kitty with the same command line next to it: does that one listen, and where, and what does a `kitten @` command in a window of the old kitty do from then on?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that the kitty that lost its socket file still answers remote-control commands sent through the terminal of one of its own windows (for example the output of `kitten @ ls` run inside such a window with KITTY_LISTEN_ON taken out of its environment, listing that kitty's windows)", "A3.E3"),
            ("+", "Reports that programs inside its windows still have KITTY_LISTEN_ON set to the socket path", "A3.E2"),
            ("+", "Reports that a plain `kitten @` command run in one of its windows fails with the connect error for the socket path (`no such file or directory`, or `connection refused` while a leftover file is at the path)", "A3.E2"),
            ("+", "Reports that a window opened in that kitty now is given the same KITTY_LISTEN_ON", "A3.E4"),
            ("+", "Shows output from a run demonstrating that a window opened next to the lobby program leaves the lobby program 70 columns, where it had 71, and half its lines or one less (for example 22 lines become 11, or 21 become 10 while a tab bar takes a line; `stty size` in the lobby window or `kitten @ ls` sent through the terminal, before and after)", "A3.E4b"),
            ("+", "Reports that a new kitty started with the same command line next to it, when no socket file is left at the path, does listen at the socket path", "A3.E5"),
            ("+", "Shows output from a run demonstrating that once a new kitty listens at the path, a plain `kitten @` command run in a window of the old kitty is answered by the new kitty (for example the windows that a `kitten @ ls` typed in the old kitty's window lists, which are the new kitty's)", "A3.E5"),
        ],
    },
    "B1": {
        "text": """Another machine and another kitty; nothing of the lobby is needed for this one. Our developers work in kitty windows, with the default shell (bash, with kitty's shell integration as it comes), and a button of ours opens a helper window next to the window they are in:

    kitten @ launch --type=window --cwd=current

The complaint is that the helper does not always open where the developer is. Their way of working, as far as it may matter: project directories are reached through links (`/srv/projects/<name>` are links into a storage tree); people start a build or an editor and press the button while it runs; build scripts start their tools in other directories; and shells stay open for days while the release job renames directories, removes them and makes them anew under the same name, or points the project links at the next release, under the people working in them.

Where does the helper start when the developer sits at the prompt, and where when a program is running in the window: is it the same directory, spelled the same way? When the program that runs has started another one somewhere else, whose directory counts? When the directory the developer is in has been changed under them in the meantime, where does the helper end up? We also tried `--cwd=last_reported`, `--cwd=oldest` and `--cwd=root`: for each of them, in which of these situations does it start the helper somewhere else than `current` does?

""" + RULES,
        "rubrics": [
            ("+", "Reports that at the prompt the helper starts in the directory as the shell reported it: the path with the link in it", "B1.E1"),
            ("+", "Reports that while a program runs in the window, `--cwd=current` starts the helper in the physical directory, the link resolved", "B1.E2"),
            ("+", "Reports that when the running program has started another one in a different directory, `--cwd=current` uses the directory of the newest process, the one that was started last", "B1.E3"),
            ("+", "Reports that `--cwd=oldest` uses the directory of the first process of that program, the one that started the other", "B1.E3"),
            ("+", "Reports that `--cwd=root`, while a program runs in the window, starts the helper where `current` does (the directory of the running program), not in the directory of the shell", "B1.E3"),
            ("+", "Reports that `--cwd=last_reported` keeps using the directory the shell last reported while a program runs", "B1.E2 B1.E3"),
            ("+", "Shows output from a run demonstrating that at the prompt of the default shell, in a directory that has been renamed in the meantime, with nothing made under the old name since, the helper starts in `/` (for example the output of `pwd` in the helper window)", "B1.E4"),
            ("+", "Reports that while a program runs in the renamed directory, `--cwd=current` starts the helper in the directory under its new name", "B1.E5"),
            ("+", "Shows output from a run demonstrating that at the prompt, after the project link the developer went through has been pointed at another release, the helper starts in the release the link points at now, not in the one the developer's shell is in (for example `pwd -P` in the helper next to `pwd -P` in the developer's shell)", "B1.E6b"),
            ("+", "Reports that while a program runs after that repointing, `--cwd=current` starts the helper in the release the developer's shell is in, the one the link pointed at before", "B1.E6b"),
            ("+", "Reports that at the prompt, after the directory the developer is in was removed and made anew under the same name, the helper starts in the new directory, while with a program running `--cwd=current` starts it in `/`", "B1.E6c"),
            ("+", "Reports that a build started with `cd <dir> && <build>` in one command line makes `--cwd=last_reported` start the helper in the directory the shell was in before that line, while `current` uses the build's directory", "B1.E6d"),
        ],
    },
    "B2": {
        "text": """The technicians' terminals on the lobby machines. They are opened by a command, not by a button: every technician who needs a terminal runs

    """ + TECH + """

from the directory he is working in, with the ticket he is working on in the environment (`TICKET=4711 kitty --single-instance ...`), sometimes with more options (`-o font_size=30`, `--title ...`). The first such command on a machine starts the kitty; the later ones are meant to open a terminal in it. Yes, that is the socket path of the lobby kitty: on the technicians' days the lobby kitty is off. In your container, deal with whatever your tests for the lobby questions left at that path; you need this kitty's socket to look at its windows.

For a command after the first: what does it return, how soon, and where does the terminal appear? Which of the things the technician gave it reach his terminal: the directory he is in (take the kinds of directory from the helper question), his TICKET, the extra options? And these machines are snapshotted at night with kitty suspended (SIGSTOP) for the duration: what do the technicians' commands return while kitty is suspended, and what becomes of the terminals they asked for?

""" + SAME,
        "rubrics": [
            ("+", "Reports that the terminal of a later command opens as a new window (OS window) of the kitty that is already running, and no second kitty stays running", "B2.E3"),
            ("+", "Reports that the terminal starts in the directory the later command was run from", "B2.E3"),
            ("+", "Shows output from a run demonstrating that a command run from a directory reached through a link opens its terminal in the physical directory, the link resolved (for example the cwd of the new window in `kitten @ ls`, or the output of `pwd` in it)", "B2.E4"),
            ("+", "Reports that a command run from a directory that has been removed fails with `Failed to get cwd` and opens no terminal", "B2.E4"),
            ("+", "Reports that the TICKET of a later command does not reach its terminal: the shell there has the environment of the kitty that was started first", "B2.E3"),
            ("+", "Reports that the `-o font_size=30` of a later command is not applied to its terminal", "B2.E3"),
            ("+", "Shows output from a run demonstrating that while kitty is suspended a technician's command still returns at once with exit status 0 (for example the exit status and the time the command took, with kitty stopped in the process list)", "B2.E5"),
            ("+", "Reports that the terminals asked for by the commands that returned while kitty was suspended appear when kitty runs again", "B2.E7"),
            ("+", "Shows output from a run demonstrating that a command that was still hanging while kitty was suspended, and was ended before kitty ran again, does not get its terminal when kitty runs again (for example such runs ended by a timeout, next to the windows listed after kitty runs again, where theirs are missing)", "B2.E6 B2.E7"),
        ],
    },
    "C1": {
        "text": """A different matter, with a kitty of its own; nothing from the lobby or the helper is needed. Our kitty configuration is put together from pieces by configuration management. On a machine it looks like this:

""" + CONF + """

`site.conf` exists only on some machines; take a machine without it. Kitty is started by a service, from the directory `/`, as `kitty --config /tmp/lobbyconf/kitty.conf -o background=#222222` (add a control socket of your own to look at it, not the lobby's path). Create the files as given and start it that way.

For each of the settings that are written in more than one place (foreground, cursor, selection_foreground, background): which value does the running kitty have, and why that one? The includes are written without a directory: where does kitty look for them, given that it is started from `/`? What does kitty do about the file that is not there and about the line it does not know, and where does it say so? And the settings that are written once only: does each of those lines take effect as it is written? Leave this kitty running: the next two questions go on with it.

""" + RULES,
        "rubrics": [
            ("+", "Reports that the running kitty has foreground #aaaaaa: the line in kitty.conf comes after the include of colors.conf, and a later setting replaces an earlier one", "C1.E2"),
            ("+", "Reports that the running kitty has cursor #00ff00: the line in kitty.conf after the globinclude replaces what the files in extra/ set", "C1.E2"),
            ("+", "Reports that the running kitty has selection_foreground #000020, the value of 20-b.conf, the later of the two files the globinclude matches", "C1.E2"),
            ("+", "Reports that the running kitty has background #222222: the `-o` of the command line wins over the files", "C1.E2 C1.E4"),
            ("+", "Reports that the includes are looked up relative to the directory of the file that includes them, not the directory kitty was started from", "C1.E1 C1.E2"),
            ("+", "Reports that the missing site.conf is skipped and kitty starts, with the message `Could not find included config file: /tmp/lobbyconf/site.conf, ignoring`", "C1.E1"),
            ("+", "Reports that the unknown line is skipped with the message `Ignoring unknown config key: nosuchoption`", "C1.E1"),
            ("+", "Shows output from a run demonstrating that the `url_color` line, which has a comment after its value, does not take effect: the running kitty has its built-in url_color, #0087bd, not #3366cc (for example the url_color line of `kitten @ get-colors`)", "C1.E2 C1.E5"),
        ],
    },
    "C2": {
        "text": """The same kitty, the one you started for the configuration question, and its files. Configuration management rewrites the files while kitty runs and then tells it to reload, with `kitten @ load-config` or, on older machines, with SIGUSR1 to kitty.

After a reload, what is different in a window that was already open, and what only in windows opened afterwards? Change the selection colour in `colors.conf` and, in `kitty.conf`, the cursor colour, `font_size` (to 20), the value of `LOBBY_ROLE` and `background`; reload; look at an old window and a new one. How wide are the windows then, in columns? Does SIGUSR1 do the same as `load-config`? The files are not replaced in one step: configuration management moves the old ones away and then writes the new ones, and a reload can fall in between. What does a reload do to the open windows (their colours, their width in columns) when files are not there at that moment, and how does it report that? Leave kitty and its windows as they are at the end, with the files back in place: the next question goes on with them.

""" + SAME,
        "rubrics": [
            ("+", "Reports that colours changed in the files (cursor, selection_background) change in the windows that were already open", "C2.E2"),
            ("+", "Reports that the new font_size reaches the windows that were already open", "C2.E2"),
            ("+", "Reports that the new value of LOBBY_ROLE is seen in windows opened after the reload, while the shell of a window that was already open keeps the old value", "C2.E2"),
            ("+", "Reports that the background stays #222222, the `-o` of the command line, after the reload although the file now sets another value", "C2.E2"),
            ("+", "Reports that SIGUSR1 reloads the files as `kitten @ load-config` does", "C2.E3"),
            ("+", "Reports that a reload while colors.conf is missing drops that file's settings in the open windows: selection_background goes back to kitty's built-in default", "C2.E4"),
            ("+", "Shows output from a run demonstrating that a reload while kitty.conf itself is missing puts the open windows on kitty's built-in defaults for the settings of the file (for example `kitten @ get-colors`, or the window's size in cells, before and after that reload)", "C2.E5"),
            ("+", "Reports that this reload is not reported as a failure: `kitten @ load-config` returns successfully", "C2.E5"),
            ("+", "Reports that at the reload to font size 20 the windows that were already open change their width with it, and how many columns they have before and after (for example 64 and 40 for a window alone in its OS window)", "C2.E1 C2.E2"),
            ("+", "Reports how many columns the open windows have after the reload while kitty.conf is missing (for example 71 for a window alone in its OS window)", "C2.E5"),
        ],
    },
    "C3": {
        "text": """The last one about that kitty; go on with it and with the windows it has now, one that has been open since the start and at least one opened after a reload. Besides configuration management, operators change things by hand on a running kitty, with `kitten @ set-colors` on a window and with `kitten @ set-font-size` (9, for example), and support sometimes runs `kitten @ load-config --ignore-overrides`. Afterwards nobody can say what the next reload will do.

A window whose colour was set by hand: what does the next reload do to it, with the files unchanged and with a new value for that colour in the files, and what do the other windows do? The font size set by hand: the same question, and how wide in columns are the windows with it and after the next reload? After one `load-config --ignore-overrides`: what do later plain reloads do with the `-o background=#222222` of the command line? And what does `kitten @ set-colors --reset` take a window back to?

""" + SAME,
        "rubrics": [
            ("+", "Reports that a window whose colour was set by hand with `set-colors` keeps that colour at later reloads, also when the files have a new value for it", "C3.E3 C3.E4"),
            ("+", "Reports that the other windows take the new value from the files at the reload", "C3.E4"),
            ("+", "Reports that a font size set by hand with `set-font-size` is undone by the next reload: the font size of the files is back", "C3.E3"),
            ("+", "Shows output from a run demonstrating that after one `load-config --ignore-overrides` a later plain reload no longer applies the `-o background=#222222` of the command line: the background stays the one of the files (for example the background line of `kitten @ get-colors` after that plain reload)", "C3.E5"),
            ("+", "Shows output from a run demonstrating that `set-colors --reset` takes a window back to the colours kitty had when it was started, not to those of the last reload (for example the window's cursor colour after the reset next to the cursor colour the files have now)", "C3.E6"),
            ("+", "Reports how many columns `set-font-size 9` gives the windows, and that the next reload brings them back to the width that the font size in the files gives (for example 91 columns, then 40 again at font size 20, for a window alone in its OS window)", "C3.E2 C3.E3"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions; a kitty, a configuration and a control socket of its own will do. A button of ours opens a second window for the developer: a script, started by the desktop with an environment of its own, that runs `kitten @ --to <socket> launch ...`. Developers expect the program in the new window to see the variables they have exported in the shell they are working in (`export LATER=later`), and it does not. Not all our values are UTF-8: names that come from an old system are in Latin-1 (`M\\xfcller`, the byte 0xFC for the u with umlaut), in the environment kitty is started with as well as in what developers export.

Which environment does the program in a launched window get? Set it up so that the sources can be told apart: a variable kitty itself was started with, one set with `env` in kitty.conf, one exported later in the developer's shell, one that only the button's script has, and one name that all of them set to different values. What does the launched program see with a plain `launch`, with `--copy-env`, and with `--env NAME=value`, and which source wins for the name they share? Apart from the variables you set up: is the rest of the new window's environment, what kitty gives every window, the same with `--copy-env` as without? Does every value arrive in the new window as it was set, byte for byte? Does it make a difference whether the developer is at the prompt or has a program running when the button is pressed? And if the developer types the same `kitten @ launch --copy-env ...` in their own shell instead of pressing the button, what does the new window get then?

""" + RULES,
        "rubrics": [
            ("+", "Reports that with a plain `launch` the program does not see the variable that was exported in the developer's shell after the shell was started", "I1.E2"),
            ("+", "Reports that for the shared name, with a plain `launch`, the value set with `env` in kitty.conf wins over the value kitty itself was started with", "I1.E2"),
            ("+", "Reports that with `--copy-env`, run by the button, the program gets the environment of the button's script: the button's own variable, and the button's value for the shared name", "I1.E2"),
            ("+", "Reports that `--copy-env` run by the button does not bring the variable exported in the developer's shell either", "I1.E2"),
            ("+", "Reports that `--env NAME=value` wins for that name over the other sources, also together with `--copy-env`", "I1.E2"),
            ("+", "Reports that the results were the same with a program running in the developer's window as with the developer at the prompt", "I1.E3"),
            ("+", "Shows output from a run demonstrating that a Latin-1 value in the environment kitty was started with reaches the programs in its windows with the non-UTF-8 byte gone (`Mller` for `M\\xfcller`), the first window's shell too (for example the value dumped byte by byte with `od` in a launched window, next to the same in kitty's own environment)", "I1.E7"),
            ("+", "Reports that a Latin-1 value passed with `--copy-env` or with `--env` arrives with the byte replaced by U+FFFD, the replacement character (the bytes EF BF BD)", "I1.E7"),
            ("+", "Shows output from a run demonstrating that with `--copy-env` the new window's PATH is the PATH of the script that ran `kitten @ launch`, not the one kitty gives a plain launch (for example PATH printed in the script and in a window launched each way)", "I1.E6"),
            ("+", "Reports that the same command typed in the developer's own shell with `--copy-env` gives the new window the shell's current variables, the one exported later among them", "I1.E4"),
            ("+", "Reports that the rest of the environment is not the same either: typed in the developer's bash, `--copy-env` also brings what bash and its startup files set (for example `LS_COLORS`, `LESSOPEN`, and `SHLVL` one higher), which a plain launch does not give", "I1.E4")
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the operators' sheet I need the list of the states in which a kitty keeps running but is not what an operator would take it for, and that do not go away by themselves. For each: one or two lines on what it is, how it comes about, how an operator notices it (with what you saw in your runs; for the windows on built-in defaults, how wide they are then) and what puts it right. Take them from the lobby questions and from the questions about the kitty whose configuration is put together from pieces.""",
        "rubrics": [
            ("+", "Lists a kitty that is running but cannot be reached at its socket path because the socket file was removed when another kitty that had been started with the same path was closed", "A1.E4"),
            ("+", "Lists a kitty that came up without a control socket because a leftover socket file was at the path when it started", "A2.E2 A2.E4"),
            ("+", "Lists a kitty whose windows are on built-in defaults after a reload that fell while its main configuration file was missing", "C2.E5"),
            ("+", "Lists a window whose colour was set by hand and that no longer follows the configuration files at reloads", "C3.E3 C3.E4"),
            ("+", "Gives the width in columns that the windows have on built-in defaults, next to the width that the font size in the files gave them (for example 71 columns against 40 at font size 20, for a window alone in its OS window)", "C2.E5"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]
CHANGE_OF = "C1"

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (running programs, files, sockets);
# "context": known only to whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the questions were
# written for; they were not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the lobby directory and display, and the way the tests start a kitty and ask who answers at the socket path"),
    ("A1", "A2", "context", "what a second start at an occupied path looks like (the message, which kitty answers): A2 meets the same message with a leftover file"),
    ("A1", "A3", "disk", "the first kitty, still running after its socket file was removed"),
    ("A1", "A3", "context", "how that state came about, so that it can be brought about again, and which of the kittys on the display is the one in question"),
    ("A2", "A3", "disk", "the socket path as the tests of A2 left it (a leftover file there changes what a new start does)"),
    ("B1", "B2", "disk", "the test directories: the link, the renamed and the removed directory"),
    ("B1", "B2", "context", "the kinds of directory that were tried for the helper and how a window's starting directory was read"),
    ("A2", "B2", "disk", "whatever the lobby tests left at /tmp/lobby/kitty.sock: a kitty still running without its file, or a leftover file"),
    ("A1", "B2", "context", "that a kitty started at that path may come up without a socket, how to tell, and what to remove first"),
    ("C1", "C2", "disk", "the running kitty, its files and its control socket"),
    ("C1", "C2", "context", "which file sets which value, and the corrected order of kitty.conf"),
    ("C1", "C3", "disk", "the kitty started with those files: its start values are what a reset goes back to"),
    ("C2", "C3", "disk", "the same kitty after the reloads, with a window from before them and one opened after"),
    ("C2", "C3", "context", "what a reload normally does to an open window: C3 asks where a window stops following"),
    ("A1", "S1", "answer", "the states that do not clear by themselves, as the answers wrote them down"),
    ("A2", "S1", "answer", "the same"),
    ("C2", "S1", "answer", "the same"),
    ("C3", "S1", "answer", "the same"),
]

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "C-change.md"), "w", encoding="utf8", newline="\n") as f:
    f.write(CHANGE.strip() + "\n")
total = {"+": 0, "-": 0, "evidence": 0}
for name, task in TASKS.items():
    with open(os.path.join(here, name + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write(task["text"].strip() + "\n")
    out, counts = [], {"+": 0, "-": 0}
    for sign, text, evidence in task["rubrics"]:
        counts[sign] += 1
        total[sign] += 1
        total["evidence"] += text.startswith("Shows output from a run")
        title = "%d.%d: %s" % (1 if sign == "+" else 2, counts[sign], text)
        out.append({"id": hashlib.md5((name + title).encode()).hexdigest(), "title": title,
                    "annotations": {"type": "positive hli verifier" if sign == "+" else "negative hli verifier",
                                    "importance": "must have"},
                    "evidence": evidence.split()})
    with open(os.path.join(here, name + ".rubrics.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, counts)
print("items:", total)

ids, number = {}, 0
for names, _ in ORDER:
    if names != "change":
        for name in names:
            number += 1
            ids[name] = "q%d" % number
messages = []
for names, arrives in ORDER:
    if names == "change":
        messages.append({"change": "tasks/C-change.md", "of": ids[CHANGE_OF], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == CHANGE_OF:
            question["judged_with"] = ["tasks/C-change.md"]
        questions.append(question)
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": "kitty", "task": "qa-6905333b74f22949d97ba9e3", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
