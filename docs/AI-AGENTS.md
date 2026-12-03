# AI tools: choosing, adding and changing them

## On the website
Click **Make my CV** → pick the AI → click **Make my CV** again.

- **Automatic**: tries the tools in order; if one fails or hits its limit, the next one takes over.
- **A named tool**: only that tool is used. If it fails, you see the error. It never switches by itself.
- **Model**: "Usual" is the setting below. The other choices come from the tool or the settings file.
- A greyed-out tool is not usable here; the text next to it says why.
- A CV you already made opens at once. Use **Make a fresh one** to choose again.

## Check what is on the server

    python3 scripts/ai_runner.py ready

## The settings file
`config/agents.json` lists the tools, in the order Automatic tries them. Nothing is fixed in the code.
To change something on your server only, create `config/agents.local.json` (same shape, not saved in git).
Entries with the same `id` override only the keys you write; new ids are added at the end.
Changes apply to the next click (the website remembers the list for about a minute). No restart needed.

Example: add a model to Claude's list, and add a new tool.

    {"agents": [
      {"id": "claude", "models": ["haiku", "sonnet", "opus", "<another model id>"]},
      {"id": "mytool", "name": "My Tool", "bin": "mytool",
       "args": ["run", "{model_args}", "{prompt}"], "model_args": ["--model", "{model}"],
       "models": ["<model id>"]}
    ]}

| Key | Meaning |
|---|---|
| `id`, `name`, `bin` | short name, name shown on the website, the command |
| `args` | the command line. Placeholders: `{prompt}`, `{model_args}`, `{max_turns}`, `{timeout}` |
| `model_args` | added where `{model_args}` is, only when a model is set. Uses `{model}` |
| `models` / `models_command` | a fixed list, or the arguments that make the tool print its models (`id<TAB>name` per line) |
| `default_model`, `model_env` | model per task (`cv`, `quick`, `*` = others), and the `.env` names that override it |
| `task_args`, `stream_args`, `allow_flag`, `deny_flag`, `flags_env` | extra arguments |
| `ready` | how to tell it is logged in: `env_any`, `files_any`, `command` with `expect` or `reject`, `hint` |
| `note` | warning shown under the choice |

## Order and models in `.env` (optional)
`AI_AGENTS=agy,claude` changes the order. `AI_MODEL`, `CV_MODEL`, `AGY_MODEL`, `AGY_CV_MODEL` set models.
Leave the AGY ones unset to use AGY's own default. A model name the tool doesn't list makes it fail.
See AGY's names with `agy models`.

## Safety
- Only someone with access to the server can edit these files. The website only picks from the list.
- A job post is text from the internet. **AGY and Gemini run with all permissions** (their command line
  skips permission questions), so a harmful job post has more room to cause trouble than with Claude,
  which is limited by `.claude/settings.json` and has web access switched off for CVs.
- Live progress lines are only shown for tools that stream them (Claude, AGY).

- Adding or updating a person from the website (People page) uses the same AI picker; see `docs/ADMIN-PEOPLE.md`.
