import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { BookOpen, Layers, Pencil, Trash2, ArrowRight, Plus, Info, FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { useLab } from "./store";
import { uid, removeCourse, isMastered, percent, type Course } from "./model";
import {
  Modal,
  Field,
  Badge,
  ProgressBar,
  Confirm,
  IconAction,
  Empty,
  PageHeading,
} from "./shared";

export function CourseEditor({
  course,
  open,
  onClose,
}: {
  course?: Course;
  open: boolean;
  onClose: () => void;
}) {
  const { setData } = useLab();
  const [name, setName] = useState(course?.name ?? "");
  const [code, setCode] = useState(course?.code ?? "");
  const [semester, setSemester] = useState(course?.semester ?? "");
  const [description, setDescription] = useState(course?.description ?? "");
  return (
    <Modal
      title={course ? "Edit course" : "Create a course"}
      description="A home for your materials, flashcards, and learning progress."
      open={open}
      onClose={onClose}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) return;
          const next: Course = {
            id: course?.id ?? uid(),
            name: name.trim(),
            code: code.trim(),
            semester: semester.trim(),
            description: description.trim(),
            demo: course?.demo ?? false,
          };
          setData((d) => ({
            ...d,
            courses: course
              ? d.courses.map((c) => (c.id === course.id ? next : c))
              : [...d.courses, next],
          }));
          toast.success(course ? "Course updated" : "Course created");
          onClose();
        }}
      >
        <Field label="Course name">
          <input
            required
            autoFocus
            maxLength={150}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Introduction to Machine Learning"
          />
        </Field>
        <div className="form-grid">
          <Field label="Course code">
            <input
              value={code}
              maxLength={40}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. CMPS 512"
            />
          </Field>
          <Field label="Semester">
            <input
              value={semester}
              maxLength={60}
              onChange={(e) => setSemester(e.target.value)}
              placeholder="e.g. Fall 2026"
            />
          </Field>
        </div>
        <Field label="Description">
          <textarea
            value={description}
            maxLength={2000}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What are you learning in this course?"
          />
        </Field>
        <div className="form-actions">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit">{course ? "Save changes" : "Create course"}</Button>
        </div>
      </form>
    </Modal>
  );
}
export function CourseCard({ course, compact = false }: { course: Course; compact?: boolean }) {
  const { data, setData } = useLab();
  const [edit, setEdit] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const cards = data.cards.filter((c) => c.courseId === course.id);
  const topics = [...new Set(cards.map((c) => c.topic))];
  const mastery = percent(cards.filter((c) => isMastered(data, c.id)).length, cards.length);
  return (
    <>
      <article className="course-card">
        <div className="course-card-header">
          <span className="course-icon">
            <BookOpen size={21} />
          </span>
          {course.demo ? (
            <Badge tone="blue">Demo course</Badge>
          ) : (
            <Badge>{course.semester || "Your course"}</Badge>
          )}
          {!compact && (
            <div className="course-action-icons">
              <IconAction label={`Edit ${course.name}`} onClick={() => setEdit(true)}>
                <Pencil />
              </IconAction>
              <IconAction label={`Delete ${course.name}`} onClick={() => setDeleting(true)}>
                <Trash2 />
              </IconAction>
            </div>
          )}
        </div>
        <p className="course-code">{course.code || "COURSE"}</p>
        <h3>{course.name}</h3>
        <p className="course-semester">{course.semester || "Semester not set"}</p>
        {!compact && (
          <p className="course-card-description">{course.description || "No description yet."}</p>
        )}
        <div className="course-metadata">
          <span>
            <Layers size={13} />
            {cards.length} flashcards
          </span>
          <span>
            <FolderOpen size={13} />
            {topics.length} topic decks
          </span>
        </div>
        <div className="course-mastery">
          <span>Course mastery</span>
          <strong>{mastery}%</strong>
        </div>
        <ProgressBar value={mastery} />
        {!compact && (
          <div className="topic-chips">
            {topics.map((topic) => (
              <Badge key={topic}>
                {topic} · {cards.filter((c) => c.topic === topic).length}
              </Badge>
            ))}
          </div>
        )}
        <div className="course-card-footer">
          <Badge tone={mastery === 100 && cards.length ? "green" : "neutral"}>
            {mastery === 100 && cards.length ? "Mastered" : "In progress"}
          </Badge>
          <Link to="/study" search={{ course: course.id }}>
            Study course <ArrowRight size={13} />
          </Link>
        </div>
      </article>
      {course.demo && (
        <div className="demo-note">
          <Info size={12} />
          <span>Illustrative demonstration data. Not verified university course content.</span>
        </div>
      )}
      {edit && <CourseEditor course={course} open onClose={() => setEdit(false)} />}
      <Confirm
        title="Delete this course?"
        description="The course, its materials, flashcards, reviews, and quiz attempts will be permanently removed. Export a backup first if you need them."
        open={deleting}
        onClose={() => setDeleting(false)}
        onConfirm={() => {
          setData((d) => removeCourse(d, course.id));
          toast.success("Course deleted");
        }}
      />
    </>
  );
}
export function CoursesPage() {
  const { data } = useLab();
  const [create, setCreate] = useState(false);
  return (
    <>
      <PageHeading
        title="My Courses"
        description="Bring every subject into one focused learning workspace."
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus />
            New course
          </Button>
        }
      />
      {data.courses.length ? (
        <div className="courses-grid">
          {data.courses.map((c) => (
            <div key={c.id}>
              <CourseCard course={c} />
            </div>
          ))}
          <Button variant="outline" className="add-course-tile" onClick={() => setCreate(true)}>
            <Plus />
            Create another course
          </Button>
        </div>
      ) : (
        <Empty
          title="Your next chapter starts here"
          description="Create a course to organize your notes and flashcard decks."
          action={
            <Button onClick={() => setCreate(true)}>
              <Plus />
              Create course
            </Button>
          }
        />
      )}
      {create && <CourseEditor open onClose={() => setCreate(false)} />}
    </>
  );
}
