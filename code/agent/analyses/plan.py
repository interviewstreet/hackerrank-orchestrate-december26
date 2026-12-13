"""The working plan one analysis fills in."""

from .. import ideate
from ..planner import allocate
from ..text import event, metric


class Plan:
    def __init__(self, req, tools, scopes, lines, trace):
        self.req, self.q, self.tools, self.trace = req, req["question"], tools, trace
        self.scopes, self.lines = scopes, lines
        self.cid = req["campaign_id"].split("_")[1]
        self.budget = float(req["budget_usd"])
        self.elig = [ln for ln in lines if ln.scope["eligible"] == 1]
        self.out = [ln for ln in lines if ln.scope["eligible"] != 1]
        self.alloc, self.left = [], self.budget
        self.recs, self.comps, self.say, self.refs, self.metric_extra = [], [], [], [], {}
        self.ev1, self.evn = event(req["success_event"], 1), event(req["success_event"])
        self.mx, self.op, self.lim = metric(req["secondary_metric"]), req["secondary_operator"], float(req["secondary_limit_pct"])
        self.keep, self.why = (lambda ln: True), {}
        self.kind = "general"
        self.looks = lambda ad, requirement, window=None, rivals=(): None  # verdict of the vision models, set by main.py
        self.reads = lambda ad, requirement, window=None, rivals=(): None  # verdict of the model that read the description
        self.pick = lambda ads, requirement, one: None  # side-by-side comparison of the ads
        self.idea = lambda mode, ad, **kw: ideate.stand_in(
            ideate.make_item(self, mode, ad, **kw)
        )  # a model's creative idea, set by main.py
        self.idea_line = ""
        self.change_line = ""  # what would change the plan, see outlook.py
        self.ask = {}  # facts the models read from the question, each checked word for word against it

    def note(self, what, **kw):
        self.trace.append({"step": "decide", "check": what, **kw})

    def fund(self, **kw):
        self.alloc, self.left = allocate(self.elig, self.budget, keep=self.keep, trace=self.trace, **kw)
        return self.alloc

    def funded(self):
        return [ln for ln, _ in self.alloc]

    def ref(self, source, detail):
        if source and all(r["source_id"] != source for r in self.refs):
            self.refs.append({"source_id": source, "detail": detail})
