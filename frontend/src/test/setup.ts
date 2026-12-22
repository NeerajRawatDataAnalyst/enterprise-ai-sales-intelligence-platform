import { configure } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// jsdom has no layout engine, so charts get a fixed size.
vi.stubGlobal("ResizeObserver", class { constructor(private cb: ResizeObserverCallback) {} observe(el: Element) { this.cb([{ target: el, contentRect: { width: 600, height: 300 } } as ResizeObserverEntry], this as never); } unobserve() {} disconnect() {} });
afterEach(cleanup);

configure({ asyncUtilTimeout: 5000 }); // pages load on demand, which can be slow the first time
