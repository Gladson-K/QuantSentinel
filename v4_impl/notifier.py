class Sink:
    def send(self, alert):
        raise NotImplementedError


class InMemorySink(Sink):
    def __init__(self):
        self.messages = []

    def send(self, alert):
        self.messages.append(alert)


class PRCommentSink(Sink):
    def __init__(self):
        self.comments = {}

    def send(self, alert):
        self.comments[alert["target"]] = alert


class SlackEphemeralSink(Sink):
    def __init__(self):
        self.messages = []

    def send(self, alert):
        self.messages.append((alert["target"], alert["text"]))


class HintsSink(Sink):
    def __init__(self):
        self.hints = {}

    def send(self, alert):
        self.hints.setdefault(alert["target"], []).append(alert["text"])


class Notifier:
    def __init__(self, sinks, policy, visible_sources=None):
        self.sinks = sinks
        self.policy = policy
        self.visible_sources = visible_sources

    def redact(self, alert):
        if self.visible_sources is not None and alert["source"] not in self.visible_sources:
            return {**alert, "text": "[restricted decision]"}
        return alert

    def emit(self, alerts, hour=None):
        sent = []
        for alert in alerts:
            if not self.policy.allow(alert, hour):
                continue
            safe = self.redact(alert)
            for sink in self.sinks:
                sink.send(safe)
            self.policy.record(alert, hour)
            sent.append(safe)
        return sent
