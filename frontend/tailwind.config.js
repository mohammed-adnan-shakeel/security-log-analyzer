/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          900: '#0b0f17',
          800: '#111827',
          700: '#1a2233',
          600: '#232d42',
        },
        severity: {
          critical: '#dc2626',
          high: '#f59e0b',
          medium: '#eab308',
          low: '#3b82f6',
        },
      },
      fontFamily: {
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
};