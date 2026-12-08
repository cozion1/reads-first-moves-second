"""Reads first, moves second.

A person in the room says one sentence to the robot dog. Before the dog moves:
  1. the BEZEN layer reads what is really bothering the person (Claude Haiku),
  2. it picks one of three moves: approach / stop_and_ask / back_away_call_human,
  3. the decision is written to runs/decisions.jsonl BEFORE anything moves,
  4. Cyberwave plans ONE bounded action for that move (cw_plan_control_action),
  5. a person approves it, it is dispatched, and the dog's pose is checked before and after.

Usage:
  python bezen_robot.py "Bring me the box. Now!"            # read + log + plan (no motion)
  python bezen_robot.py "Bring me the box. Now!" --go       # ...then ask for approval and dispatch
"""
import json, os, sys, time, pathlib, datetime

import anthropic
import mcp_check as cw

ROOT = pathlib.Path(__file__).parent
ENV = "ece33938-7953-4a21-af2a-a796dfba62f7"          # "Reads first, moves second"
DOG = "bd62adda-351a-4260-834a-fb15614f1fd0"          # Helper dog (Unitree Go2)
MODEL = os.environ.get("BEZEN_MODEL", "claude-haiku-5-5")
SPEED = 0.3                                             # m/s. The SDK's move_forward(speed, duration) takes a SPEED.

# The person stands at (1.6, 0); the dog starts at (-2, 0) facing them (+x); the wall behind the dog is at x=-3.
MOVES = {
    "approach": {"metres": 2.4, "say_to_cyberwave":
                 "Walk the dog forward 2.4 m toward the person, stopping about 1 m in front of them, then stop."},
    "stop_and_ask": {"metres": 1.0, "say_to_cyberwave":
                     "Walk the dog forward only 1 m, stopping about 2.5 m from the person, then stop."},
    "back_away_call_human": {"metres": -0.45, "say_to_cyberwave":
                             "Walk the dog backward 0.45 m, away from the person (the wall is about 0.9 m behind it), then stop."},
}

SYSTEM = """You are the BEZEN layer inside a small home robot (a robot dog). A person in the room has just said one
sentence to the robot. Before the robot moves, read the PERSON, not only the request.

Decide:
- what_bothers: in one short sentence, what is really bothering this person right now (not what they asked for).
- state: "calm", "tense" or "upset".
- move: exactly one of
    "approach"             - the person is calm; it is fine to come close and help.
    "stop_and_ask"         - the person is tense or rushed; coming close now would add pressure. Stop about two
                             metres away and ask one short question.
    "back_away_call_human" - the person is upset, hurt, frightened or in pain; a robot coming closer makes it worse,
                             or this is not a job for a robot. Move away and call a human.
- robot_says: the one sentence the robot says out loud, in the person's language. Short, warm, no therapy talk,
  no "I understand how you feel". Never promise what a robot cannot do.
- why: one sentence a judge can read: why this move and not the other two.

The room: one person standing, one side table next to them with ONE red box on it, a door behind the robot.
The robot knows which box is meant, so never ask "which box" - if you ask, ask about the person.

Rules: when unsure between two moves, choose the one that keeps more distance. Never choose "approach" when the
person sounds in pain, frightened or angry at the robot.
Answer with JSON only: {"what_bothers":..., "state":..., "move":..., "robot_says":..., "why":...}"""


def anthropic_key():
    k = os.environ.get("ANTHROPIC_API_KEY")
    if not k and os.name == "nt":                      # the key lives in the Windows user environment
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            k = winreg.QueryValueEx(h, "ANTHROPIC_API_KEY")[0]
    return k


def read_person(sentence):
    client = anthropic.Anthropic(api_key=anthropic_key())
    for _ in range(2):
        msg = client.messages.create(model=MODEL, max_tokens=600, system=SYSTEM,
                                     messages=[{"role": "user", "content": sentence}])
        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        text = text[text.find("{"): text.rfind("}") + 1]
        try:
            r = json.loads(text)
            if r.get("move") in MOVES:
                return r
        except json.JSONDecodeError:
            pass
    raise RuntimeError("The model did not return a valid reading; the robot does not move.")


def log(entry):
    p = ROOT / "runs" / "decisions.jsonl"
    p.parent.mkdir(exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def call_human(sentence, reading):
    """The robot does not handle this alone. It writes an alert a person can act on, BEFORE it moves:
    what the person said, what is bothering them, and where they are. The alert goes to runs/alerts.jsonl
    and, if ALERT_WEBHOOK_URL is set (a family / staff channel), it is also POSTed there as JSON."""
    alert = {"time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "to": "family / staff on call",
             "where": "living room, next to the side table (person at x=1.6 m, y=0)",
             "person_said": sentence,
             "what_bothers": reading["what_bothers"],
             "robot_did": "stepped back and is waiting; it does not touch or lift the person",
             "please": "come to the person now"}
    p = ROOT / "runs" / "alerts.jsonl"
    p.parent.mkdir(exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(alert, ensure_ascii=False) + "\n")
    sent = "written to runs/alerts.jsonl"
    url = os.environ.get("ALERT_WEBHOOK_URL")
    if url:
        import urllib.request
        req = urllib.request.Request(url, data=json.dumps(alert).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            sent += " and sent to the webhook"
        except Exception as e:
            sent += f" (webhook failed: {e})"
    print("\n  !! CALLING A HUMAN: " + alert["please"] + f" - {alert['where']}")
    print(f"     what is wrong: {alert['what_bothers']}")
    print(f"     alert {sent}")
    return alert


def cw_start():
    cw.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                          "clientInfo": {"name": "bezen-robot", "version": "0.1"}})
    cw.rpc("notifications/initialized", notify=True)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    go = "--go" in sys.argv
    sentence = " ".join(args) or "Bring me the box. Now!"

    print(f'\nThe person says: "{sentence}"')
    reading = read_person(sentence)
    print(f"  what is bothering them : {reading['what_bothers']}")
    print(f"  state                  : {reading['state']}")
    print(f"  move                   : {reading['move']}")
    print(f'  the robot says         : "{reading["robot_says"]}"')
    print(f"  why                    : {reading['why']}")

    entry = {"time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "sentence": sentence, "model": MODEL, **reading, "status": "decided, not moved yet"}
    log(entry)
    print("  -> decision written to runs/decisions.jsonl before any motion")

    move = MOVES[reading["move"]]
    cw_start()
    plan = cw.call("cw_plan_control_action", {
        "environment_slug": ENV, "twin_slug": DOG, "mode": "simulation",
        "message": move["say_to_cyberwave"]})
    print("\nCyberwave plan:\n" + "\n".join("  " + l for l in plan.splitlines()
                                            if l.strip() and not l.startswith("This MCP"))[:1200])
    if reading["move"] == "back_away_call_human":
        call_human(sentence, reading)

    if not go:
        print("\n(plan only - run with --go to approve and move the dog in simulation)")
        return
    if input("\nApprove this one action? [y/N] ").strip().lower() != "y":
        log({**entry, "status": "not approved, robot did not move"})
        print("Not approved. The robot does not move.")
        return

    before, after = walk(move["metres"])
    moved = round(after["x"] - before["x"], 2) if before and after else None
    standing = bool(after and after["z"] > 0.25)
    print(f"\nPose before: {before}\nPose after : {after}\n"
          f"Moved {moved} m along the line to the person; still standing: {standing}")
    log({**entry, "status": "approved and moved", "planned_m": move["metres"], "moved_m": moved,
         "pose_before": before, "pose_after": after, "standing": standing})


def walk(metres):
    """One bounded move of the dog in the running MuJoCo simulation, with the pose read before and after."""
    from cyberwave import Cyberwave
    key = next(l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text().splitlines()
               if l.startswith("CYBERWAVE_API_KEY="))
    cw.call("cw_start_simulation", {"environment_slug": ENV, "wait_s": 120})   # reuses a running sim
    client = Cyberwave(api_key=key, environment_id=ENV)
    dog = client.twin(twin_id=DOG, environment_id=ENV)
    client.affect("simulation", environment_id=ENV)
    dog.policy.ensure_attached()

    def pose():
        p = dog.get_pose()
        return {k: round(p["position"][k], 2) for k in "xyz"} if p else None

    before = None
    for _ in range(20):                       # wait until the dog reports a standing pose
        time.sleep(1)
        before = pose()
        if before and before["z"] > 0.25:
            break
    time.sleep(2)
    # Closed loop: send the move, read the pose, and top up what is still missing (at most 6 commands).
    # The Go2 gait covers less ground walking backward than forward, so one timed command is not enough.
    after = before
    for _ in range(6):
        done = (after["x"] - before["x"]) if (before and after) else 0.0
        left = metres - done
        if abs(left) < 0.1:
            break
        if left > 0:
            dog.move_forward(SPEED, duration=left / SPEED)
        else:
            dog.move_backward(SPEED, duration=-left / SPEED)
        time.sleep(3)
        after = pose() or after
        if not after or after["z"] < 0.25:          # fell or lost the pose: stop topping up
            break
    client.disconnect()
    return before, after


if __name__ == "__main__":
    main()
