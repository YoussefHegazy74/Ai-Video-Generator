import React from "react";

type IconProps = React.SVGProps<SVGSVGElement> & { size?: number };

const base = (size = 18) => ({
  width: size,
  height: size,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
});

export const BookIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5z" />
    <path d="M4 5.5v16" />
    <path d="M8 7h8M8 11h6" />
  </svg>
);

export const UploadIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M12 16V4" />
    <path d="m7 9 5-5 5 5" />
    <path d="M5 20h14" />
  </svg>
);

export const PlayIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="m8 5 11 7-11 7z" fill="currentColor" stroke="none" />
  </svg>
);

export const SparkIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="m12 3 1.4 4.1L17.5 8.5l-4.1 1.4L12 14l-1.4-4.1-4.1-1.4 4.1-1.4z" />
    <path d="m18.5 15 .8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" />
  </svg>
);

export const SendIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="m3 11 18-8-8 18-2.5-7.5z" />
    <path d="M10.5 13.5 21 3" />
  </svg>
);

export const ChevronIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="m9 6 6 6-6 6" />
  </svg>
);

export const CheckIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="m5 12 4 4L19 6" />
  </svg>
);

export const AlertIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M12 4 21 20H3z" />
    <path d="M12 9v5M12 17.5v.1" />
  </svg>
);

export const ClockIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  </svg>
);

export const VideoIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <rect x="3" y="5" width="13" height="14" rx="2" />
    <path d="m16 10 5-3v10l-5-3z" />
  </svg>
);

export const FileIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M6 3h8l4 4v14H6z" />
    <path d="M14 3v5h4M9 13h6M9 17h4" />
  </svg>
);

export const GlobeIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <circle cx="12" cy="12" r="9" />
    <path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18" />
  </svg>
);

export const ChatIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M4 5h16v11H8l-4 4z" />
    <path d="M8 9h8M8 12.5h5" />
  </svg>
);

export const PlusIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M12 5v14M5 12h14" />
  </svg>
);

export const ExternalIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M14 4h6v6M20 4 10 14" />
    <path d="M20 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h5" />
  </svg>
);

export const MenuIcon: React.FC<IconProps> = ({ size, ...props }) => (
  <svg {...base(size)} {...props}>
    <path d="M4 7h16M4 12h16M4 17h16" />
  </svg>
);
