import type { Metadata } from "next";
import { Overpass, Overpass_Mono } from "next/font/google";
import "./globals.css";

const sans = Overpass({ subsets: ["latin"], variable: "--sans" });
const mono = Overpass_Mono({ subsets: ["latin"], variable: "--mono" });

export const metadata: Metadata = {
  title: "Sumaq Kawsay: vuelos a puertas",
  description: "Demostración de un solver híbrido clásico-cuántico",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${sans.variable} ${mono.variable}`}>
      <body>
        {children}
        <footer className="credit">
          Fork de{" "}
          <a href="https://github.com/LeandroES/Quantum-Sumaq-Kawsay">Quantum Sumaq Kawsay</a>{" "}
          (MIT), de Leandro Igor Estrada Santos, Luis Esteban Vega Benitez, Rafael Fernando Zaferson Ortiz y
          Victor Javier Aragón Lobon. Los resultados del equipo original provienen de simulaciones en Qiskit; la demo indica si cada ejecución fue en simulador o en hardware real.
        </footer>
      </body>
    </html>
  );
}
