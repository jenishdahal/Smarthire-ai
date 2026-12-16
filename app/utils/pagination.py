from flask import request


def paginate(query, per_page=None, default=10):
    page = request.args.get("page", 1, type=int) or 1
    per_page = per_page or default
    return query.paginate(page=max(1, page), per_page=per_page, error_out=False)


def url_args(**overrides):
    """Current query args minus page, with overrides - for building pagination/sort links."""
    args = {k: v for k, v in request.args.items() if k != "page" and v not in ("", None)}
    args.update({k: v for k, v in overrides.items() if v is not None})
    return args
