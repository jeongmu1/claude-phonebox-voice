# Contributing

Issues and pull requests are welcome in English. For anything bigger than a small fix, open an issue first so we can agree on the approach.

## Good places to help

- Test or improve a language by actually speaking it
- Add a language (see the README)
- Support for other terminals, such as iTerm2
- Testing on other macOS versions and Intel Macs

## Working on it

You need a Mac with the Xcode Command Line Tools. There are no other dependencies, and it should stay that way.

```sh
/usr/bin/python3 tests/test_languages.py
/usr/bin/python3 tests/test_learn.py
/usr/bin/python3 tests/test_install.py
```

The tests use a temporary home folder and a fake PhoneBox. They do not touch your own setup. `install.py` does change your PhoneBox, and saves a backup first.

## Rules

- **Nothing leaves the Mac except to the paired phone.** No analytics, no cloud speech, no new network requests.
- **Never pass speech or chat text to a shell as code.** Pass it as data, and check that the target is a running Claude session before sending.
- Show chat text in pages with `textContent`, never `innerHTML`.
- Do not change the visible Terminal tab unless the user asked for it.
- Put user-facing text in `lang/`, in every language. Say so in the pull request if a translation needs a native speaker.
- Write code comments and commit messages in English. Keep each pull request to one topic.

A maintainer reviews every pull request before merging. By contributing, you agree that your work is released under the [MIT license](LICENSE).
