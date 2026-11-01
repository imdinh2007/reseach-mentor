"""Choose which optional content is included in a backend snapshot."""

from mentor.models import Project


def project_for_storage(project: Project, backend: str) -> dict:
    value = project.to_dict()
    if backend == "sql" and not project.save_transcripts:
        from mentor.methods.qual import segment

        for transcript in value.get("methods", {}).get("transcripts", []):
            if transcript.get("text_omitted") is not True:
                transcript["segment_count"] = len(
                    segment(
                        transcript.get("text", ""),
                        transcript.get("segment_mode", "paragraph"),
                    ).segments
                )
            transcript["text"] = ""
            transcript["text_omitted"] = True
    return value
