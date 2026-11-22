"""Proposals unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.repository import ProposalRepository


class ProposalsUnitOfWork(GenericSqlAlchemyUnitOfWork[Proposal, ProposalRepository]):
    """A transaction over the proposals."""

    repository_class = ProposalRepository
