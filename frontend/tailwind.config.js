/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#14213D',
        ivory: '#FAF9F6',
        beige: '#E8DFD3',
        gold: '#C9A66B',
        charcoal: '#222222',
      },
      fontFamily: {
        serif: ['"Playfair Display"', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        luxury: '0 8px 30px -10px rgba(20, 33, 61, 0.08)',
      },
    },
  },
  plugins: [],
};
