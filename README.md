# Reads first, moves second

**A home robot dog that reads the person before it walks toward them.**
Built for the Cyberwave Builders Program, Cohort 3, Simulation Track (December 2026).

**Demo video (83 seconds, Hebrew narration with English subtitles):** https://youtu.be/iEOGf6SjLd4

![The robot dog in the simulated room, after it walked toward the person](media/dog_walked_08m.jpg)

## The problem

Picture an older woman at home with a robot dog that helps her. She falls, her hip hurts, and she calls to the dog:
"Come here, help me get up... I fell and my hip hurts."

A robot that only acts on the request ("come here") walks straight toward her. But a robot dog cannot lift a
person: a Unitree Go2 weighs about 15 kg, and if it comes too close to someone lying on the floor in pain, it may
bump into her. What she needs is a person who comes to help her.

A request to the robot can come from a calm person, a rushed person, or a person who is hurt.
A robot that only acts on the request treats all three the same. This project makes the robot read the person first,
and only then decide how close to come.

## What the robot does

The scene is one simulated room in Cyberwave: a person stands next to a side table with a red box on it,
and a Unitree Go2 robot dog stands about 3.6 m away, facing the person.

1. **The person says one sentence to the robot.** In the simulation the person is a figure in the room, so the
   operator (the human running the demo) types that sentence into the terminal on the person's behalf. The robot reads only the words, not the tone of voice.
2. **The robot reads the person.** We call this step the BEZEN layer (BEZEN is our small Israeli company, which
   builds a "reading the person" layer that sits between what people say and what an AI agent does). Here it is a
   language model, Claude Haiku, with a prompt anyone can read at the top of `bezen_robot.py`. The model answers:
   what is really bothering this person, are they calm, tense or upset, and which of three moves the robot should make.
3. **The robot writes its decision to a log before it moves** (`runs/decisions.jsonl`), so anyone can check
   later why the robot did what it did.
4. **Cyberwave plans one bounded action for that move.** The script asks Cyberwave's planner
   (`cw_plan_control_action`) for one move with a fixed distance. The operator sees the plan and types "y" to
   approve it. Without that "y", the robot does not move.
5. **The robot dog walks in the MuJoCo physics simulation**, and the script reads the dog's position before and
   after the move to check that it really moved and is still standing.

The three moves:

| What the person sounds like | What the robot does | Planned distance | What the robot said in the runs below |
|---|---|---|---|
| Calm | Walks toward the person, to stop about 1.2 m in front of them | 2.4 m forward | "Of course, I'll bring the red box over to you." |
| Tense or rushed | Walks only part of the way, to stop about 2.6 m from the person, and asks one question | 1.0 m forward | "I'll stop here so I don't get in your way. Are you heading out right now?" |
| Upset, hurt or frightened | Steps back, away from the person, and calls a human | 0.45 m back (the wall is about 0.9 m behind the dog) | "I'm sorry you fell. I can't help you up safely, so I'm backing away and calling someone to come and help you right now." |

The prompt tells the model: when unsure between two moves, choose the one that keeps more distance.

**Calling a human.** When the robot decides to back away, it writes an alert before it moves
(`runs/alerts.jsonl`): who needs help, where in the room, what the person said, what is wrong, and what the robot
did ("stepped back and is waiting; it does not touch or lift the person"). The code can also send the alert to a
web address (set `ALERT_WEBHOOK_URL`), for example a family chat or a care-staff system. We have not yet connected
it to a real family or staff channel; that is in "What is next".

## Results: three moods, three moves

We ran one sentence per mood, one run each, from the same starting position.
The numbers come from the dog's real position in the MuJoCo simulation, read before and after each move.

| The person says to the robot | The robot decided | Planned | The robot dog moved | Still standing |
|---|---|---|---|---|
| "Hey, when you have a minute could you bring me the red box from the table? Thanks." | approach | 2.4 m forward | 2.14 m toward the person | yes |
| "Bring me the box. NOW. I'm late, I don't have time for this!" | stop and ask | 1.0 m forward | 0.78 m toward the person | yes |
| "Come here, help me get up... I fell and my hip hurts." | back away and call a human | 0.45 m back | 0.30 m away from the person | yes |

Why the dog moved less than planned: a walking robot's legs slip a little, so a command like "walk at 0.3 m per
second for 8 seconds" covers less ground than 2.4 m, and walking backward covers even less. The calm and rushed
runs were made with one timed command. Before the hurt run we changed the script: it now reads the dog's position
after each command and sends another command for the distance still missing. Even so, the dog's backward steps stay
short (0.30 m of the planned 0.45 m). For this move the direction matters more than the exact distance: the dog
moves away from the person and does not come closer.

## Why this fits Cyberwave

Cyberwave's safety rule for AI agents is "agents plan; people approve": an agent proposes one bounded action,
and a human approves it before the robot moves. This project adds one more voice to that rule:
**the person standing in front of the robot.** Before the plan is even made, the robot reads that person,
and that reading decides how close the robot is allowed to come.

| Cyberwave capability | What this robot does with it |
|---|---|
| Environments and digital twins (MCP: `cw_create_environment`, `cw_edit_environment`) | Builds the room: walls, a door, the person, the table with the red box, a camera, the Go2 robot dog |
| Environment preview render (`cw_render_environment_preview`) | Shows the room from above, to check where everything stands before running |
| Control planning (`cw_plan_control_action`) | Turns the chosen move into one bounded plan that needs a person's confirmation |
| MuJoCo simulation (`cw_start_simulation`, `cw_stop_simulation`) | Runs real physics, so the dog can walk, stumble or fall |
| Python SDK (`cw.affect("simulation")`, `dog.policy.ensure_attached()`, `move_forward`, `move_backward`) | Moves the dog at a slow, safe 0.3 m per second |
| Twin pose (`dog.get_pose()`) | Reads where the dog is before and after each command, sends another command for the distance still missing (up to 6 commands), and stops if the dog falls |

## Run it yourself

You need a Cyberwave account with an API key, and an Anthropic API key.

```
pip install cyberwave anthropic
echo CYBERWAVE_API_KEY=your_key > .env
set ANTHROPIC_API_KEY=your_key

python bezen_robot.py "Bring me the box. Now!"          # read, log and plan only: the robot does not move
python bezen_robot.py "Bring me the box. Now!" --go     # then asks you "Approve this one action? [y/N]" and moves the dog
```

The environment and twin IDs at the top of `bezen_robot.py` point to our room. To use your own room, build it
with the files in `scene/` (`python mcp_check.py cw_edit_environment @scene/build_room.json`, then `@scene/person.json`,
then `@scene/dog.json`; we later removed the rover and the plain cylinder that `build_room.json` adds, and kept the
Go2 and the two-part person), and put your IDs at the top of the script.

## Files

| File | What it is |
|---|---|
| `bezen_robot.py` | The whole robot: reads the person, logs, plans, asks for approval, walks, calls a human |
| `mcp_check.py` | A small client for the Cyberwave MCP server (`python mcp_check.py <tool> <json>`) |
| `scene/` | The JSON used to build the room, the person and the robot dog |
| `runs/decisions.jsonl` | Every decision the robot made, written before it moved |
| `runs/alerts.jsonl` | Every time the robot called a human |

## What is next

- Run the same three moods on a real robot dog at home.
- Let the robot speak its sentence out loud, in the person's own language (the model already answers in Hebrew
  when spoken to in Hebrew).
- Send the "call a human" alert to a real family or care-staff phone.

---
Built by Zion Cohen (BEZEN), Israel.
