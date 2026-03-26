import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import './Home.css';

const quickScenarios = [
  { id: 'quick', label: 'Быстро поесть', icon: '⚡' },
  { id: 'budget_1000', label: 'До 1000 ₽', icon: '💰' },
  { id: 'meeting', label: 'Для встречи', icon: '👥' },
  { id: 'dairy_free', label: 'Без молочки', icon: '🥗' },
  { id: 'protein', label: 'Белковый прием', icon: '💪' },
  { id: 'nearby', label: 'Рядом 10 минут', icon: '📍' },
];

export default function Home({ user }) {
  const navigate = useNavigate();
  const [selectedScenarios, setSelectedScenarios] = useState([]);

  const toggleScenario = (scenarioId) => {
    setSelectedScenarios((prev) => {
      if (prev.includes(scenarioId)) {
        return prev.filter((id) => id !== scenarioId);
      }
      return [...prev, scenarioId];
    });
  };

  const handleSearch = () => {
    const params = new URLSearchParams();
    selectedScenarios.forEach((scenario) => {
      params.append('scenario', scenario);
    });
    navigate(`/results?${params.toString()}`);
  };

  return (
    <div className="page">
      <div className="header">
        <div className="header-content">
          <div className="logo">
            <span>🍽️</span>
            Food Concierge
          </div>
          <button
            className="icon-button"
            onClick={() => navigate('/profile')}
            aria-label="Профиль"
          >
            <span className="icon">👤</span>
          </button>
        </div>
      </div>

      <main className="main">
        <div className="container">
          <div className="home-hero">
            <h1>Где сегодня поесть?</h1>
            <p className="hero-subtitle">
              Подберем 3-4 подходящих места с готовыми вариантами заказа
            </p>
          </div>

          <div className="quick-scenarios">
            <h3 className="section-title">Быстрые сценарии</h3>
            <div className="scenarios-grid">
              {quickScenarios.map((scenario) => (
                <button
                  key={scenario.id}
                  className={`scenario-chip ${selectedScenarios.includes(scenario.id) ? 'active' : ''}`}
                  onClick={() => toggleScenario(scenario.id)}
                >
                  <span className="scenario-icon">{scenario.icon}</span>
                  <span className="scenario-label">{scenario.label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="context-summary">
            <div className="context-item">
              <span className="context-icon">📍</span>
              <span className="context-text">Москва, центр</span>
            </div>
            <div className="context-item">
              <span className="context-icon">⏰</span>
              <span className="context-text">Сейчас</span>
            </div>
          </div>

          <button
            className="btn btn-primary btn-full search-button"
            onClick={handleSearch}
          >
            Найти места
          </button>

          <div className="info-cards">
            <div className="info-card">
              <span className="info-icon">🎯</span>
              <h4>Знакомое и новое</h4>
              <p>Сочетаем проверенные места с новыми открытиями</p>
            </div>
            <div className="info-card">
              <span className="info-icon">🍱</span>
              <h4>Готовые наборы</h4>
              <p>2 варианта заказа в каждом месте</p>
            </div>
            <div className="info-card">
              <span className="info-icon">✅</span>
              <h4>Учитываем всё</h4>
              <p>Ваши ограничения, бюджет и предпочтения</p>
            </div>
          </div>
        </div>
      </main>

      <div className="bottom-nav">
        <div className="bottom-nav-content">
          <button className="nav-item active">
            <span className="nav-icon">🏠</span>
            <span>Главная</span>
          </button>
          <button className="nav-item" onClick={() => navigate('/profile')}>
            <span className="nav-icon">👤</span>
            <span>Профиль</span>
          </button>
        </div>
      </div>
    </div>
  );
}
