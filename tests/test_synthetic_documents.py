import fitz

from modules.operations.synthetic import documents as docs


def test_diagram_facts_only_in_image():
    svc = {"key": "billing-api", "name": "Billing API", "description": "d", "tier": 1, "team": "payments", "is_production": True,
           "depends_on": ["payments-gateway", "billing-db"], "dependents": ["api-gateway"],
           "components": [{"name": "ledger-writer", "implementation": "ledger-sync"}]}
    g = docs.architecture_doc(svc)
    pdf = fitz.open(stream=g.pdf, filetype="pdf")
    assert pdf.page_count == 2
    assert "payments-gateway" not in pdf[1].get_text()  # dependency names exist only inside the diagram
    assert any(q["complexity"] == "diagram" for q in g.qrels)


def test_scanned_memo_has_no_text_layer():
    g = docs.scanned_memo_doc("b1", [("q?", "Weekend owner: Payments", "Payments")])
    assert fitz.open(stream=g.pdf, filetype="pdf")[0].get_text().strip() == ""
