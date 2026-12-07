"""
Router in front of the concrete child DAO.

``ChildQuery`` inherits from ``app.dal.sql.child_dao.ChildDAO`` and is what
``ChildService`` is written against.
"""

from app.dal.sql.child_dao import ChildDAO


class ChildQuery(ChildDAO):
    """Everything ``ChildService`` needs to read and write child settings."""
