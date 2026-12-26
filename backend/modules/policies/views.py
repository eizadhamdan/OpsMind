from rest_framework.response import Response
from rest_framework.views import APIView

from core.yaml_config import load_yaml
from modules.policies import engine


class PolicyConfigView(APIView):
    def get(self, request):
        return Response(load_yaml("policies.yaml"))


class PolicySimulateView(APIView):
    """Try the deterministic rules with hand-made judgments (useful for learning / demos)."""

    def post(self, request):
        cfg = load_yaml("policies.yaml")
        d = request.data
        kind = d.get("kind", "incident")
        if kind == "incident":
            res = engine.route_incident(d.get("judgments", {}), d.get("service", {}), d.get("sla", {}), cfg)
        elif kind == "ticket":
            res = engine.route_ticket(d.get("judgments", {}), cfg)
        else:
            res = engine.evaluate_action(d.get("action", {}), d.get("judgments", {}), d.get("context", {}), cfg)
        return Response(res.to_dict())
