import { Link } from "react-router-dom";

type Props = {
  id: string;
  title: string;
};

export function ChatListItem({
  id,
  title,
}: Props) {
  return (
    <Link
      to={`/chat/${id}`}
      className="
        block
        p-3
        rounded
        hover:bg-slate-100
      "
    >
      {title}
    </Link>
  );
}