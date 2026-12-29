# AI Code Reviewer

Reviews your git changes with a local model and comments only on lines you actually changed.

Runs on your own computer with a free local model. No API key, no paid service.

## Set up

Install [Ollama](https://ollama.com) and Python 3.11 or newer, then:

```
ollama create local-ai -f Modelfile
pip install -r requirements.txt
```

If your computer is slow, set the environment variable `OLLAMA_TIMEOUT` to the number of seconds to wait
for a reply. Without it, that is 300.

## Use it

```
python review.py          # uncommitted changes
python review.py --staged # only what you picked with git add
python review.py main     # everything since main
python review.py main --min high     # serious problems only
python review.py main --only src     # one folder or file
python review.py main --save review.md     # a checklist for the pull request
python review.py main --json     # for other programs
python review.py main --github   # in GitHub Actions, shows each problem next to its line
```

To skip more files, list them in `.reviewignore` in the top folder, one pattern on each line, such as
`docs/**` or `**/*.svg`.

## How it works

1. The git diff is parsed and every line gets its real line number. A large change is split by file.
   Lock files, minified files and deleted files are left out.
2. The model returns problems in a fixed format: file, line, severity, problem and fix.
3. Code removes any comment that does not point at a line you added.
4. The command fails if something serious is found, so it can be used in a git hook.

## Limits

- A small local model misses bugs and raises false alarms. It does not replace a human review.
- It sees only the changed lines and a little around them, not the whole project.
- The automated tests (`pytest`) use a stand-in for the model. Answer quality with a real model
  has not been measured.
