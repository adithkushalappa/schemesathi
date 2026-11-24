"use client";

import dynamic from "next/dynamic";

// History lives in localStorage, so the console renders on the client only.
const ConsoleClient = dynamic(() => import("./Console"), { ssr: false });
export default ConsoleClient;
