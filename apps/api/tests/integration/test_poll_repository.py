from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pulse_api.application.poll_service import PollService
from pulse_api.domain.entities import Poll
from pulse_api.infrastructure.db.repository import SqlAlchemyPollRepository


async def test_add_and_get_round_trips_through_real_postgres(db_session: AsyncSession) -> None:
    repo = SqlAlchemyPollRepository(db_session)
    poll = Poll.create("Tabs or spaces?", ["Tabs", "Spaces"])

    await repo.add(poll)
    fetched = await repo.get(poll.id)

    assert fetched is not None
    assert fetched.question == "Tabs or spaces?"
    assert {o.label for o in fetched.options} == {"Tabs", "Spaces"}


async def test_save_persists_vote_counts(db_session: AsyncSession) -> None:
    repo = SqlAlchemyPollRepository(db_session)
    poll = Poll.create("Tabs or spaces?", ["Tabs", "Spaces"])
    await repo.add(poll)

    poll.cast_vote(poll.options[0].id)
    await repo.save(poll)

    reloaded = await repo.get(poll.id)
    assert reloaded is not None
    assert reloaded.total_votes == 1


async def test_simultaneous_votes_are_all_counted(db_session: AsyncSession) -> None:
    poll = Poll.create("Tabs or spaces?", ["Tabs", "Spaces"])
    await SqlAlchemyPollRepository(db_session).add(poll)
    # One session per vote, as the API opens one per request.
    sessions = async_sessionmaker(db_session.bind, expire_on_commit=False)

    async def vote() -> None:
        async with sessions() as session:
            await PollService(SqlAlchemyPollRepository(session)).cast_vote(
                poll.id, poll.options[0].id
            )

    await asyncio.gather(*(vote() for _ in range(20)))

    async with sessions() as session:
        reloaded = await SqlAlchemyPollRepository(session).get(poll.id)
    assert reloaded is not None
    assert reloaded.total_votes == 20
