import React from 'react';

interface SolidCheckIconProps {
  size?: number;
  className?: string;
  circleColor?: string;
  checkColor?: string;
}

/**
 * Filled circular badge with a crisp white checkmark.
 */
export const SolidCheckIcon: React.FC<SolidCheckIconProps> = ({
  size = 16,
  className = '',
  circleColor = 'currentColor',
  checkColor = '#FFFFFF',
}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 20 20"
    fill="none"
    aria-hidden="true"
    className={`shrink-0 ${className}`.trim()}
  >
    <circle cx="10" cy="10" r="10" fill={circleColor} />
    <path
      d="M6.25 10.3L8.75 12.8L13.85 7.5"
      stroke={checkColor}
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);

