import argparse
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from .arxiv import ImportRequest, ArxivPaper, fetch_papers
from .db import engine
from .models import DataSource, Work, WorkVersion


def import_papers(session: Session, papers: list[ArxivPaper]) -> int:
    source_id = session.scalar(insert(DataSource).values(name="arxiv", base_url="https://arxiv.org")
        .on_conflict_do_update(index_elements=["name"], set_={"base_url": "https://arxiv.org"}).returning(DataSource.id))
    inserted = 0
    for paper in papers:
        work_id = session.scalar(insert(Work).values(source_id=source_id, external_id=paper.external_id)
            .on_conflict_do_update(index_elements=["source_id", "external_id"], set_={"external_id": paper.external_id})
            .returning(Work.id))
        values = paper.model_dump(exclude={"external_id"})
        result = session.scalar(insert(WorkVersion).values(work_id=work_id, **values)
            .on_conflict_do_nothing(index_elements=["work_id", "version"]).returning(WorkVersion.id))
        inserted += result is not None
    return inserted


def main():
    parser = argparse.ArgumentParser(description="Import public arXiv metadata; failures exit nonzero.")
    parser.add_argument("--category", default="astro-ph.GA")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    request = ImportRequest(category=args.category, limit=args.limit)
    papers = fetch_papers(request)
    with Session(engine) as session, session.begin():
        inserted = import_papers(session, papers)
    print(f"fetched={len(papers)} inserted_versions={inserted}")


if __name__ == "__main__":
    main()
