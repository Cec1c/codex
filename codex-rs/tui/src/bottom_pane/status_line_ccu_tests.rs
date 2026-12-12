use super::*;
use pretty_assertions::assert_eq;
use ratatui::style::Stylize;

fn line_text(line: &Line<'_>) -> String {
    line.to_string()
}

#[test]
fn fitted_status_line_retains_only_visible_links() {
    let url = "https://github.com/openai/codex/pull/47717";
    let mut line = HyperlinkLine::from("model");
    line.line.push_span(" · ");
    line.push_span("PR #47717".into(), Some(url));
    line.line.push_span(" · ");
    line.line.push_span("context 90%");
    let fitted = fit_hyperlink_status_line_to_width(line.clone(), 20);
    assert_eq!(fitted.line.to_string(), "model · PR #47717");
    assert_eq!(fitted.hyperlinks, line.hyperlinks);
    let fitted = fit_hyperlink_status_line_to_width(line, 7);
    assert_eq!(fitted.line.to_string(), "model");
    assert!(fitted.hyperlinks.is_empty());
}

#[test]
fn ccu_progress_and_timing_preserve_the_following_pull_request_link() {
    let theme = crate::ccu_theme::parse_theme(
        include_str!("../../assets/ccu-claude-theme.json"),
        "rainbow_color",
        1,
    )
    .expect("theme");
    let url = "https://github.com/openai/codex/pull/47717";
    let line = status_line_from_segments_with_theme(
        [
            (StatusLineItem::ContextProgress, theme.progress(6)),
            (StatusLineItem::SessionTiming, "⏱ 18s ⚡8s".to_string()),
            (StatusLineItem::PullRequestNumber, "PR #47717".to_string()),
        ],
        true,
        None,
        Some(url),
        |_| None,
        Some(&theme),
    )
    .expect("status line");
    let end = line.line.width();
    assert_eq!(
        line.hyperlinks,
        vec![crate::terminal_hyperlinks::TerminalHyperlink::web(
            end - "PR #47717".len()..end,
            url.to_string(),
        )],
    );
    assert!(line.line.to_string().contains("⚡8s"));
}

#[test]
fn responsive_status_line_drops_complete_trailing_segments() {
    let line = Line::from(vec![
        "🦊 gpt-5.6-sol[xhigh]".cyan(),
        " │ ".dim(),
        "42.7K/353K".green(),
        " │ ".dim(),
        "[█░░░░░░░░░] 9%".green(),
        " │ ".dim(),
        "⏱ 1s ⚡0s".cyan(),
    ]);

    let rendered = [72, 60, 40, 16]
        .into_iter()
        .map(|width| {
            let fitted = fit_status_line_to_width(line.clone(), width);
            format!("{width:>2}: {}", line_text(&fitted))
        })
        .collect::<Vec<_>>()
        .join("\n");

    insta::assert_snapshot!("ccu_status_line_responsive_widths", rendered);
}

#[test]
fn claude_status_line_preserves_colored_segments_at_narrow_widths() {
    use ratatui::buffer::Buffer;
    use ratatui::layout::Rect;
    use ratatui::widgets::Widget;
    let theme = crate::ccu_theme::parse_theme(
        include_str!("../../assets/ccu-claude-theme.json"),
        "rainbow_color",
        1,
    )
    .expect("theme");
    let line = status_line_from_segments_with_theme(
        [
            (
                StatusLineItem::ModelWithReasoning,
                "🐱 gpt-6-astra[high]".to_string(),
            ),
            (StatusLineItem::ContextTokens, "60.3K/1M".to_string()),
            (StatusLineItem::ContextProgress, theme.progress(6)),
            (StatusLineItem::SessionTiming, "⏱ 18s ⚡8s".to_string()),
            (StatusLineItem::Quota, "15.00 CNY".to_string()),
        ],
        true,
        None,
        None,
        |_| None,
        Some(&theme),
    )
    .expect("line")
    .line;
    let mut buffer = Buffer::empty(Rect::new(0, 0, 120, 4));
    for (y, width) in [120, 80, 55, 30].into_iter().enumerate() {
        let fitted = fit_status_line_to_width(line.clone(), width);
        let text = fitted.to_string();
        assert!(!text.contains('[') || text.contains(']'));
        assert!(!text.contains('⏱') || text.contains("⚡8s"));
        assert!(!text.ends_with(" │ "));
        fitted.render(Rect::new(0, y as u16, width as u16, 1), &mut buffer);
    }
    insta::assert_snapshot!(format!("{buffer:?}"));
}
