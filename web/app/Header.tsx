import { logout } from "./login/actions";

export default function Header({ view }: { view: string }) {
  return (
    <header className="sign">
      <span className="gate-mark" aria-hidden>P1</span>
      <strong>Sumaq Kawsay</strong>
      <span className="sign-view">{view}</span>
      <form action={logout}><button className="quiet">Salir</button></form>
    </header>
  );
}
