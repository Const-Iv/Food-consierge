import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import './Results.css';

export default function Results({ user }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState([]);

  useEffect(() => {
    loadRecommendations();
  }, []);

  const loadRecommendations = async () => {
    setLoading(true);

    try {
      const requestData = {
        user_id: user.id,
        lat: 55.7558,
        lon: 37.6173,
        time_budget_min: 35,
        budget_limit_rub: 1000,
        service_mode: 'dine_in',
        goal_type: 'quick_meal',
        context_snapshot: {
          scenarios: searchParams.getAll('scenario'),
        },
      };

      const { data: request, error: requestError } = await supabase
        .from('recommendation_requests')
        .insert([requestData])
        .select()
        .single();

      if (requestError) throw requestError;

      const { data: venues, error: venuesError } = await supabase
        .from('venues')
        .select('*')
        .eq('status', 'active')
        .eq('city_id', user.city_id || 'moscow')
        .limit(3);

      if (venuesError) throw venuesError;

      const enhancedResults = venues.map((venue, index) => ({
        ...venue,
        relationship_type: index === 0 ? 'familiar' : 'new',
        relationship_label: index === 0 ? 'Ваше место' : 'Новое место для вас',
        eta_minutes: 8 + index * 3,
        fit_explanation: getFitExplanation(venue, index),
        menu_options: generateMenuOptions(venue),
        risk_note: 'Соусы лучше уточнить',
        confidence_level: 'high',
      }));

      setResults(enhancedResults);
    } catch (error) {
      console.error('Error loading recommendations:', error);
    } finally {
      setLoading(false);
    }
  };

  const getFitExplanation = (venue, index) => {
    const explanations = [
      {
        short: 'Рядом, быстро, подходит под ваш запрос',
        bullets: [
          `${8 + index * 3} минут пешком`,
          'Можно уложиться в 35 минут',
          'Есть варианты без молочки',
          'Средний чек в бюджете',
        ],
      },
      {
        short: 'Похоже на ваши удачные выборы',
        bullets: [
          `${8 + index * 3} минут пешком`,
          'Подходящая кухня',
          'Хорошие отзывы',
          'Быстрое обслуживание',
        ],
      },
    ];
    return explanations[index % 2];
  };

  const generateMenuOptions = (venue) => {
    return [
      {
        id: 1,
        title: 'Легкий белковый',
        items: [
          { name: 'Курица с рисом', price: 620 },
          { name: 'Овощной салат', price: 240 },
        ],
        total_price: 860,
        total_kcal: 540,
        total_protein: 38,
      },
      {
        id: 2,
        title: 'Сытный вариант',
        items: [
          { name: 'Салат с лососем', price: 710 },
          { name: 'Вода', price: 120 },
        ],
        total_price: 830,
        total_kcal: 410,
        total_protein: 31,
      },
    ];
  };

  if (loading) {
    return (
      <div className="page">
        <div className="loading-screen">
          <div className="spinner"></div>
          <div className="loading-steps">
            <p>Ищем рядом подходящие места</p>
            <p>Проверяем меню и ограничения</p>
            <p>Собираем варианты заказа</p>
          </div>
        </div>
      </div>
    );
  }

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
          <div className="logo">
            <span>🍽️</span>
            Food Concierge
          </div>
          <div style={{ width: '40px' }}></div>
        </div>
      </div>

      <main className="main">
        <div className="container">
          <div className="results-header">
            <h2>3 подходящих варианта</h2>
            <p className="results-subtitle">
              2 знакомых + 1 новое место под ваш запрос
            </p>
          </div>

          <div className="results-list">
            {results.map((result) => (
              <div key={result.id} className="result-card card">
                <div className="result-header">
                  <div className="result-title-row">
                    <h3>{result.name}</h3>
                    <span className={`relationship-badge ${result.relationship_type}`}>
                      {result.relationship_label}
                    </span>
                  </div>
                  <div className="result-meta">
                    <span className="meta-item">
                      <span className="meta-icon">⏱️</span>
                      {result.eta_minutes} мин
                    </span>
                    <span className="meta-item">
                      <span className="meta-icon">💰</span>
                      ~{result.avg_check_rub} ₽
                    </span>
                  </div>
                </div>

                <div className="result-explanation">
                  <p className="explanation-short">{result.fit_explanation.short}</p>
                  <ul className="explanation-bullets">
                    {result.fit_explanation.bullets.map((bullet, idx) => (
                      <li key={idx}>{bullet}</li>
                    ))}
                  </ul>
                </div>

                <div className="menu-options">
                  <h4>Варианты заказа</h4>
                  {result.menu_options.map((option) => (
                    <div key={option.id} className="menu-option">
                      <div className="option-header">
                        <span className="option-title">{option.title}</span>
                        <span className="option-price">{option.total_price} ₽</span>
                      </div>
                      <ul className="option-items">
                        {option.items.map((item, idx) => (
                          <li key={idx}>
                            <span>{item.name}</span>
                            <span>{item.price} ₽</span>
                          </li>
                        ))}
                      </ul>
                      <div className="option-nutrition">
                        {option.total_kcal} ккал • {option.total_protein}г белка
                      </div>
                    </div>
                  ))}
                </div>

                <div className="result-footer">
                  <div className="risk-confidence">
                    <span className="risk-note">⚠️ {result.risk_note}</span>
                    <span className="confidence-badge high">
                      Высокая уверенность
                    </span>
                  </div>
                  <div className="action-buttons">
                    <button
                      className="btn btn-primary"
                      onClick={() => navigate(`/venue/${result.id}`)}
                    >
                      Открыть в 2ГИС
                    </button>
                    {result.phone_primary && (
                      <a
                        href={`tel:${result.phone_primary}`}
                        className="btn btn-secondary"
                      >
                        📞
                      </a>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}
