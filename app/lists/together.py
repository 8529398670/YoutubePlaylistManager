"""Devices of one person playing the same playlist, in step.

For each person and playlist there is one state while anyone has it open: the
item, the place, whether it plays, the speed. A device says what its person
did, and that becomes the state for all of them. Each device holds a request
(wait) that is answered when something changed.

One device leads: the one that acted last. Only it reports what was played, so
devices in step do not count twice, and only its own slips (a wait for the
network) move the others. When it leaves, another one that is there leads.

This is kept in memory only, and belongs to the event loop: every call here has
to come from it. After a restart the devices say again where they are.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass , field
from typing import Awaitable , Callable

# How long one request is held. Below what a proxy allows.
HOLD_SECONDS = 25.0
# How often a held request looks whether its device is still there.
LOOK_SECONDS = 2.0
# A device that has not asked for this long has left.
AWAY_SECONDS = 6.0
MAX_DEVICES = 20

Key = tuple[ str , int , str ]


@dataclass
class Device:
    label: str
    seen: float
    holding: int = 0


@dataclass
class State:
    item: str
    place: float
    playing: bool
    rate: float
    # Seconds of its time limit that are used up.
    played: float


@dataclass
class Room:
    state: State | None = None
    # Goes up with every change of the state. It starts at the clock, so a
    # device never takes a new room for the old one.
    version: int = 0
    at: float = 0.0
    by: str = ""
    devices: dict[ str , Device ] = field( default_factory=dict )
    changed: asyncio.Event = field( default_factory=asyncio.Event )

    def present( self ) -> dict[ str , Device ]:
        now = time.monotonic()
        self.devices = { name: each for name , each in self.devices.items() if each.holding or now - each.seen < AWAY_SECONDS }
        return self.devices

    def leader( self ) -> str:
        there = self.present()
        if self.by not in there:
            self.by = next( iter( there ) , "" )
        return self.by

    def mark( self ) -> str:
        """Says everything a device would want to hear of."""
        return f"{self.version}.{self.leader()}.{len( self.devices )}"

    def now( self ) -> State | None:
        """The state, with the place it has come to by now."""
        if self.state is None or not self.state.playing:
            return self.state
        passed = time.monotonic() - self.at
        return State( self.state.item , self.state.place + passed * self.state.rate , True , self.state.rate , self.state.played + passed )

    def wake( self ) -> None:
        self.changed.set()
        self.changed = asyncio.Event()


class Rooms:
    def __init__( self ) -> None:
        self.rooms: dict[ Key , Room ] = {}
        self.closed = False

    def enter( self , key: Key , device: str , label: str ) -> Room:
        """The room, with this device in it."""
        for other in [ each for each , room in self.rooms.items() if each != key and not room.present() ]:
            del self.rooms[ other ]
        room = self.rooms.get( key )
        # What the last one left behind is old: whoever comes now has a place
        # of their own.
        if room is None or not room.present():
            room = self.rooms[ key ] = Room( version=time.time_ns() // 1_000_000 )
        known = room.devices.get( device )
        if known is None:
            if len( room.devices ) >= MAX_DEVICES:
                del room.devices[ min( room.devices , key=lambda name: room.devices[ name ].seen ) ]
            room.devices[ device ] = Device( label , time.monotonic() )
            room.wake()
        else:
            known.label , known.seen = label , time.monotonic()
        return room

    def say( self , key: Key , device: str , label: str , state: State , slip: bool ) -> Room:
        """What a device does now. slip: nobody asked for it, it only fell
        behind, which counts from the leader alone."""
        room = self.enter( key , device , label )
        if slip and room.state is not None and room.leader() != device:
            return room
        room.state , room.at , room.by = state , time.monotonic() , device
        room.version += 1
        room.wake()
        return room

    def leave( self , key: Key , device: str ) -> None:
        room = self.rooms.get( key )
        if room is not None and room.devices.pop( device , None ) is not None:
            room.wake()

    async def wait( self , key: Key , device: str , label: str , mark: str , gone: Callable[ [] , Awaitable[ bool ] ] ) -> Room:
        """The room once it is not as mark says any more, or after a while."""
        room = self.enter( key , device , label )
        mine = room.devices[ device ]
        until = time.monotonic() + HOLD_SECONDS
        mine.holding += 1
        try:
            while room.mark() == mark and not self.closed and time.monotonic() < until:
                changed = room.changed
                try:
                    await asyncio.wait_for( changed.wait() , min( LOOK_SECONDS , max( 0.01 , until - time.monotonic() ) ) )
                except TimeoutError:
                    if await gone():
                        break
        finally:
            mine.holding -= 1
            mine.seen = time.monotonic()
        return room

    def close( self ) -> None:
        """Answers everything that is held; main calls it on shutdown."""
        self.closed = True
        for room in self.rooms.values():
            room.wake()
