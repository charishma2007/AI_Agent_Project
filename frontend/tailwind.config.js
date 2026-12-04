/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#14213D',
        ivory: '#F6F9FC',
        beige: '#DFE8F1',
        gold: '#C9A66B',
        charcoal: '#344454',
        softBlue: '#EAF3FB',
        accentBlue: '#557FA5',
        softGreen: '#EAF5EE',
        softLavender: '#F1EEFA',
      },
      fontFamily: {
        serif: ['"Playfair Display"', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        luxury: '0 3px 16px -8px rgba(39, 69, 101, 0.10)',
      },
    },
  },
  plugins: [],
};
