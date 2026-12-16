from app.core.constants import PaginationEnum


def get_offset(page: int, page_size: int) -> int:
    page = max(page, int(PaginationEnum.DEFAULT_PAGE))
    page_size = min(
        max(page_size, 1),
        int(PaginationEnum.MAX_PAGE_SIZE),
    )
    return (page - 1) * page_size
