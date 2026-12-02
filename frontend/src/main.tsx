// App entry: design CSS, providers (query, tooltips, chat, rail), splash, toaster, router.
import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import { createQueryClient } from "./api/queries";
import { ChatProvider } from "./app/chat";
import { RailProvider } from "./app/rail";
import { createRouter } from "./app/router";
import { Splash } from "./app/Splash";
import { Toaster } from "./app/toast";
import { TooltipProvider } from "./components/Overlay";
import "./design/index.css";

const queryClient = createQueryClient();
const router = createRouter();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <ChatProvider>
          <RailProvider>
            <RouterProvider router={router} />
          </RailProvider>
        </ChatProvider>
        <Toaster />
        <Splash />
      </TooltipProvider>
    </QueryClientProvider>
  </StrictMode>,
);
