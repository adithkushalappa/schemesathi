import Console from "../../components/ConsoleClient";

// The console is client-only and reads ?q=&corpus=&mode= from the URL itself.
export default function ChatPage() {
  return <Console />;
}
