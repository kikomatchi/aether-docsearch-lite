from app.config import Settings
from app.database import Database, rank_chunks, tokenize_query
from app.errors import ServiceError
from app.schemas import SearchResponse


def search(database: Database, settings: Settings, query: str, k: int | None) -> SearchResponse:
    top_k = settings.default_top_k if k is None else k
    if not 1 <= top_k <= settings.max_top_k:
        raise ServiceError(422, "INVALID_TOP_K", "k must be between 1 and the configured maximum.")

    if len(query) > settings.max_query_length:
        raise ServiceError(400, "QUERY_TOO_LONG", "The search query exceeds the length limit.")
    query = query.strip()
    if not query:
        raise ServiceError(400, "EMPTY_QUERY", "Search query must not be empty.")

    with database.connect() as connection:
        terms = tokenize_query(connection, query)
        if not terms:
            raise ServiceError(400, "NO_SEARCH_TERMS", "Search query must contain a searchable term.")
        if len(terms) > settings.max_query_terms:
            raise ServiceError(400, "TOO_MANY_QUERY_TERMS", "The search query contains too many distinct terms.")
        match = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        results = rank_chunks(connection, match, top_k)

    return SearchResponse(query=query, k=top_k, count=len(results), results=results)
