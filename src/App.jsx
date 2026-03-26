import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { supabase } from './lib/supabase';
import Home from './pages/Home';
import Onboarding from './pages/Onboarding';
import Results from './pages/Results';
import VenueDetails from './pages/VenueDetails';
import Profile from './pages/Profile';
import Auth from './pages/Auth';
import './App.css';

function App() {
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      setSession(session);
      setLoading(false);
      if (session) {
        loadUser(session.user.id);
      }
    });

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session);
      if (session) {
        loadUser(session.user.id);
      } else {
        setUser(null);
      }
    });

    return () => subscription.unsubscribe();
  }, []);

  const loadUser = async (userId) => {
    const { data, error } = await supabase
      .from('users')
      .select('*')
      .eq('id', userId)
      .single();

    if (data) {
      setUser(data);
    }
  };

  if (loading) {
    return (
      <div className="loading-screen">
        <div className="spinner"></div>
        <p>Загрузка...</p>
      </div>
    );
  }

  return (
    <Router>
      <Routes>
        <Route
          path="/"
          element={
            session ? (
              user?.onboarding_completed ? (
                <Home user={user} />
              ) : (
                <Navigate to="/onboarding" replace />
              )
            ) : (
              <Navigate to="/auth" replace />
            )
          }
        />
        <Route
          path="/auth"
          element={session ? <Navigate to="/" replace /> : <Auth />}
        />
        <Route
          path="/onboarding"
          element={
            session ? (
              <Onboarding user={user} onComplete={() => loadUser(session.user.id)} />
            ) : (
              <Navigate to="/auth" replace />
            )
          }
        />
        <Route
          path="/results"
          element={session ? <Results user={user} /> : <Navigate to="/auth" replace />}
        />
        <Route
          path="/venue/:id"
          element={session ? <VenueDetails user={user} /> : <Navigate to="/auth" replace />}
        />
        <Route
          path="/profile"
          element={session ? <Profile user={user} /> : <Navigate to="/auth" replace />}
        />
      </Routes>
    </Router>
  );
}

export default App;
