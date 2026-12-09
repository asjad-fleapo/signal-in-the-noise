// Icon + avatar sprite copied from design/dost/_frame-template.html (@shell:sprite). Render once in AppShell.
// Use: <Icon id="i-check" className="w-4 h-4" />
export function Icon({ id, className }: { id: string; className?: string }) {
  return (
    <svg className={className} aria-hidden="true">
      <use href={`#${id}`} />
    </svg>
  );
}

export default function Sprite() {
  return (
<svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true"><defs>
<symbol id="i-doc" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M6.5 2.5H13l5 5v12.5A1.5 1.5 0 0 1 16.5 21.5h-10A1.5 1.5 0 0 1 5 20V4a1.5 1.5 0 0 1 1.5-1.5z"/><path d="M13 2.5v5h5"/><path d="M8.5 9h2.5M8.5 12.5h7M8.5 16h7"/></g></symbol>
<symbol id="i-check" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"/></symbol>
<symbol id="i-hourglass" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M6.5 3h11M6.5 21h11"/><path d="M8 3v2.5c0 2 4 4.5 4 6.5s-4 4.5-4 6.5V21M16 3v2.5c0 2-4 4.5-4 6.5s4 4.5 4 6.5V21"/></g></symbol>
<symbol id="i-warn" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M12 6.5v7"/><path d="M12 17.6v.1"/></g></symbol>
<symbol id="i-tri" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.3v.2"/></g></symbol>
<symbol id="i-cap" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M2.5 9 12 4.5 21.5 9 12 13.5z"/><path d="M6.5 11v4.5c0 1.5 2.5 3 5.5 3s5.5-1.5 5.5-3V11"/><path d="M21.5 9v5"/></g></symbol>
<symbol id="i-speaker" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/></g></symbol>
<symbol id="i-play" viewBox="0 0 24 24"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></symbol>
<symbol id="i-pause" viewBox="0 0 24 24"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor"/></symbol>
<symbol id="i-back" viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-down" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-arrow" viewBox="0 0 24 24"><path d="M4 12h15M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-tri-up" viewBox="0 0 24 24"><path d="M12 6l8 12H4z" fill="currentColor"/></symbol>
<symbol id="i-tri-down" viewBox="0 0 24 24"><path d="M12 18L4 6h16z" fill="currentColor"/></symbol>
<symbol id="i-bell" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/></g></symbol>
<symbol id="i-clip" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M9 3.5h6v3H9z"/><path d="M9 5H6.5A1.5 1.5 0 0 0 5 6.5v13A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-13A1.5 1.5 0 0 0 17.5 5H15"/></g></symbol>
<symbol id="i-link" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></g></symbol>
<symbol id="i-attach" viewBox="0 0 24 24"><path d="M20 11.5l-8 8a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.7 17.2a1.7 1.7 0 0 1-2.4-2.4L15 7" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-upload" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M12 16V4.5M7.5 9 12 4.5 16.5 9"/><path d="M4.5 15v3.5a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5V15"/></g></symbol>
<symbol id="i-download" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M12 4.5V16M7.5 11.5 12 16l4.5-4.5"/><path d="M4.5 15v3.5a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5V15"/></g></symbol>
<symbol id="i-sparkle" viewBox="0 0 24 24"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" fill="currentColor"/></symbol>
<symbol id="i-eyeoff" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 3l18 18"/><path d="M10.6 6.1A9.7 9.7 0 0 1 12 6c5 0 9 6 9 6a16 16 0 0 1-3 3.5M6.3 7.6C4 9.2 3 12 3 12s4 6 9 6a8.7 8.7 0 0 0 4-1"/></g></symbol>
<symbol id="i-copy" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4h-9A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8"/></g></symbol>
<symbol id="i-ext" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></g></symbol>
<symbol id="i-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"/></symbol>
<symbol id="i-search" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20.5 20.5"/></g></symbol>
<symbol id="i-filter" viewBox="0 0 24 24"><path d="M4 6h16M7 12h10M10 18h4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"/></symbol>
<symbol id="i-clock" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></g></symbol>
<symbol id="i-lock" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/></g></symbol>
<symbol id="i-info" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.6v.2"/></g></symbol>
<symbol id="i-refresh" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4h-4"/></g></symbol>
<symbol id="i-rupee" viewBox="0 0 24 24"><path d="M7 5h10M7 9h10M7 5h3.5a4 4 0 0 1 0 8H7l7 7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="i-wifi-off" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 3l18 18"/><path d="M2.5 9a14 14 0 0 1 5-3M11 5a14 14 0 0 1 10.500 4M6 12.500a9 9 0 0 1 4-2M14.500 10.800a9 9 0 0 1 3.500 1.700M9.500 16a4 4 0 0 1 5 0"/><path d="M12 19.500v.1"/></g></symbol>
<symbol id="i-moon" viewBox="0 0 24 24"><path d="M19.500 14.500A8 8 0 0 1 9.500 4.500a8 8 0 1 0 10 10z" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round"/></symbol>
<symbol id="i-scissors" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><circle cx="6.500" cy="7" r="2.500"/><circle cx="6.500" cy="17" r="2.500"/><path d="M8.700 8.300 20 18M8.700 15.700 20 6"/></g></symbol>
<symbol id="t-home" viewBox="0 0 24 24"><path d="M3.5 10.5 12 3.5l8.5 7V19.5a1 1 0 0 1-1 1H15v-6H9v6H4.5a1 1 0 0 1-1-1z" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round"/></symbol>
<symbol id="t-research" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20.5 20.5"/><path d="M7.5 12l2-2.2 1.8 1.6 2.2-2.6"/></g></symbol>
<symbol id="t-report" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="4.500" y="3.500" width="15" height="17" rx="2.500"/><path d="M8.500 8.500h7M8.500 12h7M8.500 15.500h4"/></g></symbol>
<symbol id="t-feed" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></g></symbol>
<symbol id="t-shock" viewBox="0 0 24 24"><path d="M13.500 2.500 5 13.500h6l-1 8 8.500-11h-6z" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round"/></symbol>
<symbol id="t-port" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5V12h8.5"/></g></symbol>
<symbol id="t-learn" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 5.5A2 2 0 0 1 6 3.5h13.5v15H6a2 2 0 0 0-2 2z"/><path d="M4 20.5v-15M8.5 8h7"/></g></symbol>
<symbol id="t-behind" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><rect x="3.500" y="4.500" width="17" height="15" rx="2.500"/><path d="M7.500 10l2.500 2.500-2.500 2.500M12.500 15h4"/></g></symbol>
<symbol id="logo" viewBox="0 0 24 24"><path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7a2.5 2.5 0 0 1-2.5 2.5H11l-4.5 4v-4A2.5 2.5 0 0 1 4 13.5z" fill="none" stroke="currentColor" strokeWidth="2"/><path d="M7.5 11h1.5l1.2-2.5 1.8 5 1.3-2.5h3.2" fill="none" stroke="#FFA94D" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></symbol>
<symbol id="av-bull" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="#16A34A"/><path d="M13.5 17.5C9.5 16.5 8 12 9.5 9c1 3.5 3.2 5.2 6 6M26.5 17.5c4-1 5.5-5.5 4-8.5-1 3.5-3.2 5.2-6 6" fill="#fff"/><ellipse cx="20" cy="23" rx="8" ry="8.5" fill="#fff"/><ellipse cx="20" cy="27" rx="5.2" ry="3.4" fill="#BBF7D0"/><circle cx="17" cy="20" r="1.4" fill="#14532D"/><circle cx="23" cy="20" r="1.4" fill="#14532D"/><circle cx="18" cy="27.2" r=".9" fill="#14532D"/><circle cx="22" cy="27.2" r=".9" fill="#14532D"/></symbol>
<symbol id="av-bear" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="#E5484D"/><circle cx="12" cy="12.5" r="4.2" fill="#fff"/><circle cx="28" cy="12.5" r="4.2" fill="#fff"/><circle cx="12" cy="12.5" r="1.8" fill="#FECACA"/><circle cx="28" cy="12.5" r="1.8" fill="#FECACA"/><circle cx="20" cy="22" r="10" fill="#fff"/><circle cx="16.5" cy="20" r="1.4" fill="#7F1D1D"/><circle cx="23.5" cy="20" r="1.4" fill="#7F1D1D"/><ellipse cx="20" cy="25.5" rx="4" ry="3" fill="#FECACA"/><ellipse cx="20" cy="24.6" rx="1.7" ry="1.1" fill="#7F1D1D"/></symbol>
<symbol id="av-skep" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="#D97706"/><circle cx="18" cy="18" r="7.5" fill="#FEF3C7" stroke="#fff" strokeWidth="3"/><path d="M15 15.8l2.2-.8M19.2 15.3l2.6.6" stroke="#92400E" strokeWidth="1.4" strokeLinecap="round"/><circle cx="16" cy="18.4" r="1.1" fill="#92400E"/><circle cx="20.4" cy="18.4" r="1.1" fill="#92400E"/><path d="M23.6 23.6 30 30" stroke="#fff" strokeWidth="4" strokeLinecap="round"/></symbol>
<symbol id="av-judge" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="#4F46E5"/><g fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M20 10v19M14.5 29h11M11 14h18"/><path d="M11 14l-3.5 8M11 14l3.5 8M29 14l-3.5 8M29 14l3.5 8"/></g><path d="M7 22h8a4 4 0 0 1-8 0zM25 22h8a4 4 0 0 1-8 0z" fill="#fff"/><circle cx="20" cy="10" r="2" fill="#fff"/></symbol>
</defs></svg>
  );
}
