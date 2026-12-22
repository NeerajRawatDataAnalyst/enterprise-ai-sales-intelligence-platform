/** Small line icons for the menu. Decorative: the label beside each one carries the meaning. */
const PATHS: Record<string, string> = {
  "/executive": "M2 2h5v6H2zM9 2h5v4H9zM9 8h5v6H9zM2 10h5v4H2z",
  "/sales": "M2 13 6 8l3 3 5-7M10 4h4v4",
  "/accounts": "M2 14V5l6-3 6 3v9M6 14v-4h4v4M5 7h1M10 7h1",
  "/products": "M2 5l6-3 6 3v6l-6 3-6-3zM2 5l6 3 6-3M8 8v6",
  "/assistant": "M2 3h12v8H7l-3 3v-3H2zM5 7h6",
  "/upload": "M8 11V2M4.5 5.5 8 2l3.500 3.500M2 11v3h12v-3",
  "/pipeline": "M2 3h4v4H2zM10 9h4v4h-4zM6 5h3a3 3 0 0 1 3 3v1",
  "/admin": "M8 2l5 2v4c0 3-2 5-5 6-3-1-5-3-5-6V4zM6 8l1.500 1.500L10.500 6.500",
};
export const Icon = ({ name }: { name: string }) => <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={PATHS[name]} /></svg>;
