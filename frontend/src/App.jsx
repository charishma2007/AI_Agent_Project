import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './context/AppContext';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import CommandCenterPage from './pages/CommandCenterPage';
import InventoryPage from './pages/InventoryPage';
import ProductsPage from './pages/ProductsPage';
import OrdersPage from './pages/OrdersPage';
import BillingPage from './pages/BillingPage';
import SuppliersPage from './pages/SuppliersPage';
import ReturnsPage from './pages/ReturnsPage';
import ReportsPage from './pages/ReportsPage';
import ActivityPage from './pages/ActivityPage';
import SettingsPage from './pages/SettingsPage';
import OwnerProfilePage from './pages/OwnerProfilePage';
import {
  ForgotOwnerPasswordPage,
  OwnerRegistrationPage,
  ResetOwnerPasswordPage,
  VerifyOwnerEmailPage,
} from './pages/OwnerAccessPages';

function OwnerRoute({ children }) {
  const { owner, authLoading, t } = useApp();
  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-ivory dark:bg-[#0D1321]">
        <div className="font-serif text-lg text-navy dark:text-gold animate-pulse">{t('brand.loading')}</div>
      </div>
    );
  }
  if (!owner) {
    return <Navigate to="/login" replace />;
  }
  return <Layout>{children}</Layout>;
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<OwnerRegistrationPage />} />
          <Route path="/verify-email" element={<VerifyOwnerEmailPage />} />
          <Route path="/forgot-password" element={<ForgotOwnerPasswordPage />} />
          <Route path="/reset-password" element={<ResetOwnerPasswordPage />} />
          <Route path="/" element={<OwnerRoute><CommandCenterPage /></OwnerRoute>} />
          <Route path="/inventory" element={<OwnerRoute><InventoryPage /></OwnerRoute>} />
          <Route path="/products" element={<OwnerRoute><ProductsPage /></OwnerRoute>} />
          <Route path="/orders" element={<OwnerRoute><OrdersPage /></OwnerRoute>} />
          <Route path="/billing" element={<OwnerRoute><BillingPage /></OwnerRoute>} />
          <Route path="/suppliers" element={<OwnerRoute><SuppliersPage /></OwnerRoute>} />
          <Route path="/returns" element={<OwnerRoute><ReturnsPage /></OwnerRoute>} />
          <Route path="/reports" element={<OwnerRoute><ReportsPage /></OwnerRoute>} />
          <Route path="/activity" element={<OwnerRoute><ActivityPage /></OwnerRoute>} />
          <Route path="/settings" element={<OwnerRoute><SettingsPage /></OwnerRoute>} />
          <Route path="/profile" element={<OwnerRoute><OwnerProfilePage /></OwnerRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}
