import About from "../components/About";
import Chat from "../components/Chat";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 space-y-8 px-4 py-8 sm:py-12">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">NyayaGPT</h1>
        <p className="text-sm text-muted">
          Answers questions about Indian securities regulation from SEBI circulars only, with a
          citation for every claim. If the circulars don&apos;t say it, it says so.{" "}
          <a href="#about" className="text-accent underline">
            How it works
          </a>
        </p>
      </header>
      <Chat />
      <About />
      <footer className="border-t border-line pt-4 text-xs text-muted">
        Not legal advice. Source documents © SEBI; linked, not redistributed.
      </footer>
    </main>
  );
}
