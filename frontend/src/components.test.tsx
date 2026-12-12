import { render, screen } from '@testing-library/react';
import SummaryTiles from './components/SummaryTiles';
import CategoryBreakdown from './components/CategoryBreakdown';
import { formatDisplayPercent } from './format';

describe('SummaryTiles', () => {
  it('shows totals', () => {
    render(<SummaryTiles total={1200} urgent={7} />);
    expect(screen.getByTestId('urgent')).toHaveTextContent('۷');
  });
});

describe('CategoryBreakdown', () => {
  it('renders all six categories when all are present', () => {
    const counts = { delivery: 4, payment: 2, refund: 1, product_quality: 1, account: 1, other: 1 };
    render(<CategoryBreakdown counts={counts} total={10} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(6);
    expect(screen.getByText(formatDisplayPercent(4, 10))).toBeInTheDocument();
  });

  it('displays zero counts for omitted categories', () => {
    render(<CategoryBreakdown counts={{ delivery: 1 }} total={1} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(6);
    expect(screen.getAllByText(formatDisplayPercent(0, 1))).toHaveLength(5);
    expect(screen.getByText(formatDisplayPercent(1, 1))).toBeInTheDocument();
  });

  it('displays zero percentages for an empty export', () => {
    render(<CategoryBreakdown counts={{}} total={0} />);
    expect(screen.getAllByText(formatDisplayPercent(0, 0))).toHaveLength(6);
  });
});
