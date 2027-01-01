"""Small repeatable smoke evaluation using synthetic profiles and an isolated database."""

from pathlib import Path
from tempfile import TemporaryDirectory
import os
import io


def evaluate(folder):
    os.environ["JOB_DB"] = str(Path(folder) / "test.db")
    os.environ.pop("ANTHROPIC_API_KEY", None)
    from main import app
    from fastapi.testclient import TestClient
    from jobs import rank, sample_jobs
    from docx import Document

    from india import india_location, is_indian, vacancy

    for place in [
        "Worldwide",
        "Remote",
        "Indiana",
        "United States, India",
        "India / UK",
        "Singapore",
        "Hyderabad, Pakistan",
        "Noida, Canada",
        "Remote - Asia",
    ]:
        assert not india_location(place), place
    for place in [
        "India",
        "Remote - India",
        "Bangalore",
        "Pune, Maharashtra, India",
        "Delhi, Gurugram",
    ]:
        assert india_location(place), place
    assert not vacancy(
        "SmartRecruiters",
        "Engineer",
        "Company",
        "Delhi",
        "https://example.org",
        "",
        "",
        country="us",
    )
    assert not is_indian({"location": "Worldwide", "source": "Remote OK"})
    profiles = {
        "Stripe": "Python SQL APIs Docker AWS backend engineer payment transaction processing",
        "Google": "Java Algorithms Python SQL GCP software engineer search systems",
        "Linear": "Full Stack React TypeScript Node.js GraphQL SQL issue management",
        "Spotify": "Data Engineer Python SQL AWS Spark Airflow streaming pipelines",
        "Figma": "Software engineer intern TypeScript React JavaScript Git WebGL canvas rendering",
    }
    ranks = []
    for target, resume in profiles.items():
        results = rank(resume, sample_jobs())
        ranks.append(
            next(i for i, j in enumerate(results, 1) if j["company"] == target)
        )
        assert all(0 <= j["score"] <= 100 for j in results)
    print(
        "Top-1 accuracy",
        ranks.count(1) / len(ranks),
        "MRR",
        sum(1 / r for r in ranks) / len(ranks),
    )
    with TestClient(app) as client:
        doc = Document()
        doc.add_heading("Experience")
        doc.add_paragraph(profiles["Spotify"])
        buf = io.BytesIO()
        doc.save(buf)
        assert client.post(
            "/api/upload", files={"file": ("resume.docx", buf.getvalue())}
        ).is_success
        state = client.get("/api/state").json()
        assert state["jobs"][0]["company"] == "Spotify"
        assert "Experience" in state["sections"]
        update = {"id": "4", "status": "Applied"}
        assert client.post("/api/change", json=update).status_code == 400
        update["approved"] = True
        assert client.post("/api/change", json=update).is_success
        assert client.post("/api/change", json=update).status_code == 409
        assert len(client.get("/api/state").json()["history"]) == 1
        for intent in ["Interview prep", "Application kit", "chat"]:
            result = client.post(
                "/api/assistant", json=dict(id="4", action=intent)
            ).json()
            assert "Spotify" in result["text"]
            export = client.post("/api/export", json=dict(text=result["text"]))
            assert Document(io.BytesIO(export.content)).paragraphs
        print(
            "Document, approval, conflict, history, routing and export checks passed."
        )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        evaluate(folder)
