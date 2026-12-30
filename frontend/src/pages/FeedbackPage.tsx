import { useEffect, useState } from "react";
import { fetchFeedback, getApiErrorMessage, submitFeedback } from "../services/api";
import type { FeedbackEntry } from "../types/prediction";

const roleOptions = ["Student", "Developer", "Evaluator", "Other"];

const formatDate = (value: string) => {
  if (!value) {
    return "Unknown date";
  }

  return new Date(value).toLocaleString();
};

function FeedbackPage() {
  const [feedbackItems, setFeedbackItems] = useState<FeedbackEntry[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState("Student");
  const [rating, setRating] = useState(5);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [successMessage, setSuccessMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const loadFeedback = async () => {
    setLoading(true);
    setErrorMessage("");

    try {
      const response = await fetchFeedback();
      setFeedbackItems(response.feedback);
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "Feedback could not be loaded. Start the local backend and try again.")
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    fetchFeedback().then((response) => {
      if (active) setFeedbackItems(response.feedback);
    }).catch((error: unknown) => {
      if (active) setErrorMessage(getApiErrorMessage(error, "Could not load local feedback."));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  const handleSubmit = async () => {
    const cleanedMessage = message.trim();

    if (!cleanedMessage) {
      setErrorMessage("Please write your feedback before submitting.");
      return;
    }

    setSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");

    try {
      const response = await submitFeedback({
        name: name.trim(),
        role,
        rating,
        message: cleanedMessage,
      });

      setFeedbackItems((current) => [response.feedback, ...current]);
      setName("");
      setRole("Student");
      setRating(5);
      setMessage("");
      setSuccessMessage("Thank you. Your feedback is now visible on this page.");
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "Feedback could not be submitted. Check the local backend and try again.")
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page feedback-page">
      <section className="feedback-hero">

        <h1>Feedback</h1>
        <p>
          Feedback is visible to everyone using this app.
        </p>
      </section>

      <section className="feedback-layout">
        <div className="feedback-form-card">
          <h2>Leave Feedback</h2>
          <p className="feedback-note">
            Do not include tokens or private information.
          </p>

          <label htmlFor="feedback-name">Name</label>
          <input
            id="feedback-name"
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Optional"
            maxLength={80}
          />

          <label htmlFor="feedback-role">Role</label>
          <select id="feedback-role" value={role} onChange={(event) => setRole(event.target.value)}>
            {roleOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>

          <span id="rating-label" className="rating-label">Rating</span>
          <div className="rating-row" role="group" aria-labelledby="rating-label">
            {[1, 2, 3, 4, 5].map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={rating === value}
                aria-label={`Rate ${value} out of 5`}
                className={rating === value ? "active" : ""}
                onClick={() => setRating(value)}
              >
                {value}
              </button>
            ))}
          </div>

          <label htmlFor="feedback-message">Feedback</label>
          <textarea
            id="feedback-message"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="What worked well? What was confusing? What should be improved?"
            maxLength={1200}
            rows={6}
          />
          <div className="feedback-character-count">
            {message.length}/1200 characters
          </div>

          {successMessage && <div className="success-box">{successMessage}</div>}
          {errorMessage && <div className="error-box">{errorMessage}</div>}

          <button
            type="button"
            className="primary-button full-width"
            onClick={handleSubmit}
            disabled={submitting}
          >
            {submitting ? "Submitting..." : "Submit Feedback"}
          </button>
        </div>

        <div className="feedback-list-card">
          <div className="feedback-list-header">
            <div>
              <h2>Public Feedback</h2>
              <p>Newest responses appear first.</p>
            </div>
            <button type="button" className="secondary-button" onClick={loadFeedback}>
              {loading ? "Loading..." : "Refresh"}
            </button>
          </div>

          {loading ? (
            <div className="empty-feedback">Loading saved feedback...</div>
          ) : feedbackItems.length === 0 ? (
            <div className="empty-feedback">
              No feedback has been submitted yet.
            </div>
          ) : (
            <div className="feedback-list">
              {feedbackItems.map((item) => (
                <article className="feedback-item" key={item.id}>
                  <div className="feedback-item-header">
                    <div>
                      <strong>{item.name || "Anonymous"}</strong>
                      <span>{item.role || "User"}</span>
                    </div>
                    <div className="feedback-rating">
                      {item.rating}/5
                    </div>
                  </div>
                  <p>{item.message}</p>
                  <time>{formatDate(item.submitted_at)}</time>
                </article>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

export default FeedbackPage;



