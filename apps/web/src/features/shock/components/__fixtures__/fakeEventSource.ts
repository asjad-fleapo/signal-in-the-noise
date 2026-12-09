/** A hand-driven stand-in for the browser's EventSource, plus a player for the recorded shock runs. */
import type { Recorded } from "./shockEvents";

export class FakeEventSource extends EventTarget {
  static all: FakeEventSource[] = [];
  closed = false;
  constructor(public url: string) {
    super();
    FakeEventSource.all.push(this);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.dispatchEvent(new Event("open"));
  }
  emit(name: string, data: unknown, id?: number) {
    this.dispatchEvent(
      new MessageEvent(name, { data: JSON.stringify(data), lastEventId: id === undefined ? "" : String(id) }),
    );
  }
  /** A dropped connection: a plain `error` event with no data. */
  drop() {
    this.dispatchEvent(new Event("error"));
  }
  /** Emit recorded events `[from, to)` with their index as the event id, as the server would. */
  play(events: readonly Recorded[], from = 0, to = events.length) {
    events.slice(from, to).forEach((e, i) => {
      this.emit(e.event, e.data, from + i);
    });
  }
}

export function latestSource(): FakeEventSource {
  const es = FakeEventSource.all.at(-1);
  if (!es) throw new Error("no EventSource opened");
  return es;
}
