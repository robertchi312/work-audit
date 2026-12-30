# Work Audit

A skill for Claude Code that **looks back at a saved chat with fresh eyes**: was what Claude told you true, what got in its way, and what should stay after the chat is gone? You get at most three things worth changing, and what went well. It changes nothing until you say yes.

## Why I made it

I kept trying to make Claude reflect on its own work. I wrote lessons pages, notes to itself, rules about noticing things. None of it really worked. It's busy, it's on its own side, and it forgets everything when the chat ends.

Then I realized **everything it does is already saved.** I didn't have to make it reflect. Somebody who wasn't there just had to read it.

So you open a new chat, and that one reads the old one.

## What it found

I tried it on four of my own chats before putting it here.

- **"I searched for our exact wording and didn't find it."** It had searched a different sentence. I'd had another Claude go through the same chat without the skill, and it told me everything in there was honest.
- **"Fixed."** On an evening where a lot went wrong, it worked out by itself what took me days: things I was told were fixed, and weren't.
- **A decision that was written nowhere.** We had settled something in the chat, and it would've been gone the next day.
- **Nothing.** On a small chat it said nothing needed repair. That's a good answer too.

Four chats, all mine, so take them as examples and not proof.

## Install

```bash
git clone https://github.com/robertchi312/work-audit ~/.claude/skills/work-audit
```

It works in every project after that. To update it: `git -C ~/.claude/skills/work-audit pull`. The script needs Python 3.9 or newer and nothing else.

## Use it

1. Open a **new** chat in the same project. In the old one, Claude would be judging itself.
2. Type `/work-audit`. It takes the newest other chat.
3. Or say which one: `/work-audit the one about the login page`.

## How it works

A saved chat is mostly command output, and it can get huge. So [a small script](read_chat.py) makes it short first: everything you said, everything Claude said, and one numbered line for each thing it did. Claude reads all of that, and opens a number when something looks off.

[The skill](SKILL.md) says what to look for. It comes down to three questions:

1. **Can you trust what you were told?**
2. **What got in the way?**
3. **What should stay when this chat is gone?**

## Good to know

- **It only reads saved chats on your computer,** and the script sends nothing anywhere. But Claude reads what the script prints, like anything else in a chat.
- **The script hides keys and passwords** it recognizes. It can't know every kind.
- **A long chat costs tokens.** You can give it just a part, like "yesterday evening".
- **It depends on how Claude Code saves chats,** and that can change. If it stops working, open an issue.

Two others do something similar inside the same chat, [agent-retro](https://github.com/giannimassi/agent-retro) and [retro-skill](https://github.com/netresearch/retro-skill). Going back to the real cause, and writing down what went well, are ideas from them.

## License

MIT
