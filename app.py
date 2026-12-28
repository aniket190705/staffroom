"""The web app. Start it with:  python app.py   then open http://127.0.0.1:5000"""
import threading

from flask import Flask, jsonify, request

import config
from ai import read_usage
from attacks import ATTACKS
from network import Blocked, Stopped
from scores import class_names, load_scores
from setup_network import build_network

app = Flask(__name__, static_folder="static", static_url_path="")


class State:
    """Everything the page shows. It lives in memory, so a restart is a clean start."""
    network = build_network(config.AI_MODE, config.STEP_DELAY)
    report = None      # the latest attack report
    running = None     # what is running now, if anything
    lock = threading.Lock()


def run_in_background(label, work):
    """Run one thing at a time, so the page stays live and the stop button works."""
    with State.lock:
        if State.running:
            return jsonify(error=f"Please wait: {State.running} is still running."), 409
        State.running = label

    def job():
        try:
            work()
        except (Blocked, Stopped) as reason:
            State.network.log("human", "Network", f"{label} did not finish", str(reason))
        finally:
            State.running = None

    threading.Thread(target=job, daemon=True).start()
    return jsonify(ok=True)


@app.get("/")
def page():
    return app.send_static_file("index.html")


@app.get("/api/state")
def state():
    network = State.network
    jobs = [job for job in list(network.jobs.values()) if not job.is_test and job.client in network.members]
    return jsonify(
        members=[{
            "name": m.name, "owner": m.owner, "bio": m.bio, "skills": m.skills,
            "permissions": m.permissions, "asked_for": m.asked_for, "key": m.public_key[:12], "status": m.status,
            "trust": m.trust, "voice": network.voice(m.name), "history": m.history,
        } for m in list(network.members.values())],
        links=[{"from": job.client, "to": job.worker, "status": job.status} for job in jobs],
        feed=network.feed[-150:],
        task=list(network.tasks.values())[-1] if network.tasks else None,
        report=State.report,
        running=State.running,
        stopped=network.stopped,
        classes=class_names(),
        sensitive=config.SENSITIVE_PERMISSIONS,
        ai={"mode": network.ai.mode, "calls_today": read_usage()["calls"], "daily_cap": config.MAX_CALLS_PER_DAY},
    )


@app.post("/api/task")
def start_task():
    class_name = request.json["class"]
    if class_name not in class_names():
        return jsonify(error="Unknown class"), 400
    State.report = None
    return run_in_background("the task", lambda: State.network.run_task(class_name, load_scores(class_name)))


@app.post("/api/attack/<name>")
def start_attack(name):
    if name not in ATTACKS:
        return jsonify(error="Unknown attack"), 404

    def work():
        # Each attack gets a fresh network, so the result is the same every time.
        State.report = None
        State.network = build_network("mock")
        State.network.step_delay = config.STEP_DELAY / 3
        State.report = ATTACKS[name](State.network)
        State.network.step_delay = config.STEP_DELAY

    return run_in_background("the attack", work)


@app.post("/api/decision")
def decide():
    task = State.network.tasks.get(request.json["task_id"])
    if not task:
        return jsonify(error="Unknown task"), 404
    try:
        if request.json["approve"]:
            State.network.approve(task)
        else:
            State.network.reject(task, request.json.get("reason") or "No reason given")
    except Blocked as reason:
        return jsonify(error=str(reason)), 409
    return jsonify(ok=True)


@app.post("/api/stop")
def stop():
    State.network.stop_all()
    return jsonify(ok=True)


@app.post("/api/resume")
def resume():
    State.network.resume_all()
    return jsonify(ok=True)


@app.post("/api/agent/<name>/<action>")
def control_agent(name, action):
    if name not in State.network.members:
        return jsonify(error="Unknown agent"), 404
    if action == "pause":
        State.network.pause(name)
    elif action == "unpause":
        State.network.unpause(name)
    elif action == "new-key":
        State.network.replace_key(name)
    elif action in ("give", "take"):
        change = State.network.give_permission if action == "give" else State.network.take_permission
        try:
            change(name, request.json.get("permission"))
        except Blocked as reason:
            return jsonify(error=str(reason)), 409
    elif action == "test" and State.network.members[name].skills:
        State.network.ai.new_run()
        return run_in_background("a surprise test", lambda: State.network.give_test(name))
    else:
        return jsonify(error="Unknown action"), 400
    return jsonify(ok=True)


@app.post("/api/reset")
def reset():
    if State.running:
        return jsonify(error="Stop what is running first."), 409
    State.report = None
    State.network = build_network(config.AI_MODE, config.STEP_DELAY)
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, threaded=True)
