import { Link } from "react-router-dom";
import styles from "./Button.module.css";

// Bouton
export default function Button({
  variant = "primary",
  size = "md",
  leftIcon,
  rightIcon,
  fullWidth = false,
  shine = false,
  loading = false,
  disabled = false,
  to,
  href,
  type = "button",
  onClick,
  children,
  className = "",
  ...rest
}) {
  const classes = [
    styles.button,
    styles[variant],
    styles[size],
    fullWidth && styles.fullWidth,
    shine && styles.shine,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const content = (
    <>
      {loading ? (
        <span className={styles.spinner} />
      ) : (
        <>
          {leftIcon}
          {children}
          {rightIcon && <span className="arrow-slide">{rightIcon}</span>}
        </>
      )}
    </>
  );

  if (to && !disabled) {
    return (
      <Link to={to} className={classes} {...rest}>
        {content}
      </Link>
    );
  }

  if (href && !disabled) {
    return (
      <a href={href} className={classes} {...rest}>
        {content}
      </a>
    );
  }

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || loading}
      className={classes}
      {...rest}
    >
      {content}
    </button>
  );
}