import { useState } from "react";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { parseApiError } from "../../utils/parseApiError";
import Panel from "../ui/Panel";
import Button from "../ui/Button";
import StarRating from "./StarRating";

/** One review, with the reviewed person's reply — and a reply box if that person is viewing. */
export default function ReviewItem({ review }) {
  const { user } = useAuth();
  const [current, setCurrent] = useState(review);
  const [replying, setReplying] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  const canReply = user?.id === current.reviewee && !current.reply;

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const { data } = await client.post(`/reviews/${current.id}/reply/`, { reply: text });
      setCurrent(data);
      setReplying(false);
    } catch (err) {
      setError(parseApiError(err, "Couldn't post your reply."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Panel className="!p-5">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium text-ink text-sm">{current.reviewer_name}</span>
        <StarRating rating={Number(current.rating)} showCount={false} />
      </div>
      <p className="text-xs text-ink/40 mt-0.5">
        {current.reviewee_role_display}
        {current.listing_title && ` · ${current.listing_title}`} · {new Date(current.created_at).toLocaleDateString()}
      </p>
      {current.comment && <p className="text-sm text-ink/70 mt-2">{current.comment}</p>}

      {current.reply && (
        <div className="mt-3 border-s-2 border-line ps-3">
          <p className="text-xs font-mono uppercase tracking-wide text-ink/40">Reply</p>
          <p className="text-sm text-ink/70">{current.reply}</p>
        </div>
      )}

      {canReply && !replying && (
        <button type="button" className="text-xs text-forest mt-2" onClick={() => setReplying(true)}>
          Reply publicly
        </button>
      )}
      {replying && (
        <form onSubmit={submit} className="mt-3 space-y-2">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={1000}
            rows={2}
            required
            className="w-full border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
            placeholder="Your reply is shown under this review. You can only reply once."
          />
          {error && <p className="text-xs text-clay">{error}</p>}
          <div className="flex gap-2">
            <Button type="submit" size="compact" isLoading={saving}>
              Post reply
            </Button>
            <Button type="button" size="compact" variant="ghost" onClick={() => setReplying(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </Panel>
  );
}
