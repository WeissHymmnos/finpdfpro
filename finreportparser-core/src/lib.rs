use pyo3::prelude::*;

#[derive(Clone, Debug)]
#[pyclass]
pub struct PyWord {
    #[pyo3(get, set)]
    pub x0: f64,
    #[pyo3(get, set)]
    pub y0: f64,
    #[pyo3(get, set)]
    pub x1: f64,
    #[pyo3(get, set)]
    pub y1: f64,
    #[pyo3(get, set)]
    pub text: String,
}

#[pymethods]
impl PyWord {
    #[new]
    pub fn new(x0: f64, y0: f64, x1: f64, y1: f64, text: String) -> Self {
        PyWord { x0, y0, x1, y1, text }
    }

    #[getter]
    pub fn cx(&self) -> f64 {
        (self.x0 + self.x1) / 2.0
    }

    #[getter]
    pub fn cy(&self) -> f64 {
        (self.y0 + self.y1) / 2.0
    }
}

#[pyfunction]
pub fn bbox_overlap(box1: (f64, f64, f64, f64), box2: (f64, f64, f64, f64)) -> f64 {
    let (x0_1, y0_1, x1_1, y1_1) = box1;
    let (x0_2, y0_2, x1_2, y1_2) = box2;

    let inter_x0 = x0_1.max(x0_2);
    let inter_y0 = y0_1.max(y0_2);
    let inter_x1 = x1_1.min(x1_2);
    let inter_y1 = y1_1.min(y1_2);

    if inter_x0 >= inter_x1 || inter_y0 >= inter_y1 {
        return 0.0;
    }

    let inter_area = (inter_x1 - inter_x0) * (inter_y1 - inter_y0);
    let area1 = (x1_1 - x0_1) * (y1_1 - y0_1);

    if area1 == 0.0 {
        return 0.0;
    }
    inter_area / area1
}

#[pyfunction]
#[pyo3(signature = (words, y_tol))]
pub fn cluster_rows(py: Python<'_>, words: Vec<Bound<'_, PyWord>>, y_tol: f64) -> Vec<Vec<Py<PyWord>>> {
    if words.is_empty() {
        return vec![];
    }

    let mut ordered = words;
    ordered.sort_by(|a, b| {
        let a_ref = a.borrow();
        let b_ref = b.borrow();
        a_ref.cy().partial_cmp(&b_ref.cy()).unwrap_or(std::cmp::Ordering::Equal)
            .then(a_ref.x0.partial_cmp(&b_ref.x0).unwrap_or(std::cmp::Ordering::Equal))
    });

    let mut rows: Vec<Vec<Py<PyWord>>> = vec![vec![ordered[0].clone().unbind()]];

    for w in ordered.into_iter().skip(1) {
        let last_row_cy = {
            let last_row = rows.last().unwrap();
            let first_word = last_row[0].borrow(py);
            first_word.cy()
        };

        if (w.borrow().cy() - last_row_cy).abs() <= y_tol {
            rows.last_mut().unwrap().push(w.unbind());
        } else {
            rows.push(vec![w.unbind()]);
        }
    }

    for row in rows.iter_mut() {
        row.sort_by(|a, b| {
            let a_ref = a.borrow(py);
            let b_ref = b.borrow(py);
            a_ref.x0.partial_cmp(&b_ref.x0).unwrap_or(std::cmp::Ordering::Equal)
        });
    }

    rows
}

#[pymodule]
fn finreportparser_core(_py: Python, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyWord>()?;
    m.add_function(wrap_pyfunction!(bbox_overlap, m)?)?;
    m.add_function(wrap_pyfunction!(cluster_rows, m)?)?;
    Ok(())
}
