
from pynest.decorators.module import Module
from pynest.events.event_emitter import EventEmitter


@Module(
    providers=(EventEmitter,),
    exports=(EventEmitter,),
)
class EventEmitterModule:
    pass
