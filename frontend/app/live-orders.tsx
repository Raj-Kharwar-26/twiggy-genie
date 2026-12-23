import { useEffect, useRef, useState } from "react";
import { Check, ChevronRight, Clock3, X } from "lucide-react";
import { stage, stages, type History } from "./commerce";

const finished = (status: string) => status === "DELIVERED" || status === "CANCELLED";

type Props = {
  orders: History[];
  update: (id: string, status: string) => void;
  open: (id: string) => void;
  expired: () => void;
};

export function LiveOrders({orders, update, open, expired}: Props) {
  const [watched, setWatched] = useState<string[]>([]);
  const [offline, setOffline] = useState<string[]>([]);
  const callbacks = useRef({update, expired});
  useEffect(() => { callbacks.current = {update, expired}; });
  // Keep the completed card visible until dismissed. Limit concurrent connections
  // so long-lived HTTP/1.1 requests leave room for chat and cart operations.
  const active = orders.filter(o => !finished(o.status)).slice(0, 3).map(o => o.order_id).join(",");
  const streams = useRef(new Map<string, EventSource>());
  useEffect(() => {
    const ids = active ? active.split(",") : [];
    const current = streams.current;
    for (const [id, stream] of current) {
      if (!ids.includes(id)) {
        stream.close();
        current.delete(id);
      }
    }
    setWatched(previous => Array.from(new Set([...ids, ...previous])).slice(0, 3));
    setOffline(previous => previous.filter(id => ids.includes(id)));
    for (const id of ids) {
      if (current.has(id)) continue;
      const source = new EventSource("/api/orders/" + id + "/events");
      current.set(id, source);
      source.onopen = () => setOffline(previous => previous.filter(key => key !== id));
      source.onerror = () => {
        if (current.get(id) !== source) return;
        setOffline(previous => previous.includes(id) ? previous : [...previous, id]);
      };
      source.addEventListener("session_expired", () => {
        if (current.get(id) !== source) return;
        source.close();
        callbacks.current.expired();
      });
      source.addEventListener("order_status", event => {
        if (current.get(id) !== source) return;
        const data = JSON.parse(event.data);
        if (data.order_id !== id) return;
        if (finished(data.status)) source.close();
        callbacks.current.update(id, data.status);
      });
    }
  }, [active]);
  useEffect(() => {
    const current = streams.current;
    return () => {
      current.forEach(stream => stream.close());
      current.clear();
    };
  }, []);

  if (!watched.length) return null;
  return <div className="live-orders" role="region" aria-label="Live orders">
    {watched.map(id => {
      const order = orders.find(o => o.order_id === id);
      if (!order) return null;
      const done = finished(order.status);
      const cancelled = order.status === "CANCELLED";
      const status = cancelled ? "Order cancelled" : stages[stage(order)];
      const lost = offline.includes(id) && !done;
      const closed = lost && streams.current.get(id)?.readyState === EventSource.CLOSED;
      return <div className="live-order" key={id}>
        <button type="button" onClick={() => open(id)} className="live-detail">
          <span className="live-symbol">{cancelled ? <X size={18}/> : done ? <Check size={18}/> : <Clock3 size={18}/>}</span>
          <span className="live-copy">
            <strong role="status" aria-atomic="true">{lost ? (closed ? "Tracking paused · View order" : "Reconnecting…") : status}</strong>
            <small>{order.restaurant.name} · #{id.slice(0,8)}</small>
          </span>
          {!cancelled && <span className="live-progress" aria-hidden="true">
            {stages.map((label, i) => <span key={label} className={i <= stage(order) ? "reached" : ""}/>)}
          </span>}
          {!done && <ChevronRight size={17}/>}
        </button>
        {done && <button type="button" aria-label="Dismiss order update" onClick={() => setWatched(ids => ids.filter(key => key !== id))}><X size={17}/></button>}
      </div>;
    })}
  </div>;
}
