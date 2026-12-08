"""Walk the Helper dog in the running MuJoCo simulation with the official SDK, and read its pose before/after.
Usage: python sdk_walk.py [forward_m]   (negative = backwards)"""
import sys, time, pathlib
from cyberwave import Cyberwave

ROOT = pathlib.Path(__file__).parent
KEY = next(l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text().splitlines() if l.startswith("CYBERWAVE_API_KEY="))
ENV = "ece33938-7953-4a21-af2a-a796dfba62f7"
DOG = "bd62adda-351a-4260-834a-fb15614f1fd0"
dist = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0

cw = Cyberwave(api_key=KEY, environment_id=ENV)
dog = cw.twin(twin_id=DOG, environment_id=ENV)
print("twin class:", type(dog).__name__)
cw.affect("simulation", environment_id=ENV, duration=600)


def where():
    for attr in ("get_pose", "pose", "get_position", "position"):
        f = getattr(dog, attr, None)
        if f is None:
            continue
        try:
            return attr, (f() if callable(f) else f)
        except Exception as e:
            return attr, f"err {e}"
    return None, None


print("BEFORE:", where())
dog.policy.ensure_attached()
time.sleep(10)
print("READY:", where())
SPEED = 0.3   # m/s - the SDK's first argument is a SPEED, not a distance
if dist >= 0:
    dog.move_forward(SPEED, duration=abs(dist) / SPEED)
else:
    dog.move_backward(SPEED, duration=abs(dist) / SPEED)
time.sleep(4)
print("AFTER:", where())
cw.disconnect()
