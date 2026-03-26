import React from 'react';
import { useNavigate } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import './Profile.css';

export default function Profile({ user }) {
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await supabase.auth.signOut();
    navigate('/auth');
  };

  return (
    <div className="page">
      <div className="header">
        <div className="header-content">
          <button
            className="icon-button"
            onClick={() => navigate('/')}
            aria-label="Назад"
          >
            <span className="icon">←</span>
          </button>
          <div className="logo">Профиль</div>
          <div style={{ width: '40px' }}></div>
        </div>
      </div>

      <main className="main">
        <div className="container">
          <div className="profile-header">
            <div className="profile-avatar">👤</div>
            <p className="profile-city">📍 {user?.city_id === 'moscow' ? 'Москва' : user?.city_id}</p>
          </div>

          <div className="profile-section card">
            <h3>Предпочтения</h3>
            <div className="preference-item">
              <span className="preference-label">Бюджет</span>
              <span className="preference-value">500-1200 ₽</span>
            </div>
            <div className="preference-item">
              <span className="preference-label">Любимые кухни</span>
              <span className="preference-value">Азиатская, Европейская</span>
            </div>
            <div className="preference-item">
              <span className="preference-label">Приоритеты</span>
              <span className="preference-value">Быстро, Полезно</span>
            </div>
          </div>

          <div className="profile-section card">
            <h3>Ограничения</h3>
            <div className="restrictions-grid">
              <span className="chip">Без молочки</span>
              <span className="chip">Без глютена</span>
            </div>
          </div>

          <div className="profile-actions">
            <button
              className="btn btn-secondary btn-full"
              onClick={() => navigate('/onboarding')}
            >
              Изменить настройки
            </button>
            <button
              className="btn btn-primary btn-full"
              onClick={handleSignOut}
            >
              Выйти
            </button>
          </div>
        </div>
      </main>

      <div className="bottom-nav">
        <div className="bottom-nav-content">
          <button className="nav-item" onClick={() => navigate('/')}>
            <span className="nav-icon">🏠</span>
            <span>Главная</span>
          </button>
          <button className="nav-item active">
            <span className="nav-icon">👤</span>
            <span>Профиль</span>
          </button>
        </div>
      </div>
    </div>
  );
}
